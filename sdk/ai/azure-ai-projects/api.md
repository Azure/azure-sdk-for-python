```py
namespace azure.ai.projects

    class azure.ai.projects.AIProjectClient(AIProjectClientGenerated): implements ContextManager 
        agents: AgentsOperations
        beta: BetaOperations
        connections: ConnectionsOperations
        datasets: DatasetsOperations
        deployments: DeploymentsOperations
        evaluation_rules: EvaluationRulesOperations
        indexes: IndexesOperations
        toolboxes: ToolboxesOperations
        voice_agents: VoiceAgentsOperations

        def __init__(
                self, 
                endpoint: str, 
                credential: TokenCredential, 
                *, 
                allow_preview: bool = False, 
                api_version: str = ..., 
                polling_interval: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        def close(self) -> None: ...

        @distributed_trace
        def get_openai_client(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                **kwargs: Any
            ) -> OpenAI: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...


namespace azure.ai.projects.aio

    class azure.ai.projects.aio.AIProjectClient(AIProjectClientGenerated): implements AsyncContextManager 
        agents: AgentsOperations
        beta: BetaOperations
        connections: ConnectionsOperations
        datasets: DatasetsOperations
        deployments: DeploymentsOperations
        evaluation_rules: EvaluationRulesOperations
        indexes: IndexesOperations
        toolboxes: ToolboxesOperations
        voice_agents: VoiceAgentsOperations

        def __init__(
                self, 
                endpoint: str, 
                credential: AsyncTokenCredential, 
                *, 
                allow_preview: bool = False, 
                api_version: str = ..., 
                polling_interval: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        async def close(self) -> None: ...

        @distributed_trace
        def get_openai_client(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncOpenAI: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...


namespace azure.ai.projects.aio.operations

    class azure.ai.projects.aio.operations.AgentInsightMonitorsOperations(AgentInsightMonitorsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_run(
                self, 
                monitor_id: str, 
                *, 
                content_type: str = "application/json", 
                lookback_hours: Optional[float] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncAgentInsightRunLROPoller: ...

        @overload
        async def begin_create_run(
                self, 
                monitor_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncAgentInsightRunLROPoller: ...

        @overload
        async def begin_create_run(
                self, 
                monitor_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncAgentInsightRunLROPoller: ...

        @distributed_trace_async
        async def cancel_run(
                self, 
                monitor_id: str, 
                run_id: str, 
                **kwargs: Any
            ) -> AgentInsightRun: ...

        @overload
        async def create(
                self, 
                *, 
                agent_name: str, 
                content_type: str = "application/json", 
                enabled: Optional[bool] = ..., 
                model_deployment_name: str, 
                priorities: Optional[AgentInsightPriorities] = ..., 
                run_interval_hours: Optional[float] = ..., 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        async def create(
                self, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        async def create(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @distributed_trace_async
        async def delete(
                self, 
                monitor_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                monitor_id: str, 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @distributed_trace_async
        async def get_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                *, 
                include_details: Optional[bool] = ..., 
                **kwargs: Any
            ) -> AgentInsight: ...

        @distributed_trace_async
        async def get_run(
                self, 
                monitor_id: str, 
                run_id: str, 
                **kwargs: Any
            ) -> AgentInsightRun: ...

        @distributed_trace
        def list(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentInsightMonitorListItem]: ...

        @distributed_trace
        def list_insights(
                self, 
                monitor_id: str, 
                *, 
                before: Optional[str] = ..., 
                categories: Optional[List[str]] = ..., 
                include_details: Optional[bool] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                severities: Optional[List[Union[str, AgentInsightSeverity]]] = ..., 
                statuses: Optional[List[Union[str, AgentInsightStatus]]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentInsight]: ...

        @distributed_trace
        def list_runs(
                self, 
                monitor_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, JobStatus]] = ..., 
                trigger: Optional[Union[str, AgentInsightRunTrigger]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentInsightRun]: ...

        @distributed_trace_async
        async def reset(
                self, 
                monitor_id: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def update(
                self, 
                monitor_id: str, 
                *, 
                content_type: str = "application/merge-patch+json", 
                enabled: Optional[bool] = ..., 
                model_deployment_name: Optional[str] = ..., 
                priorities: Optional[AgentInsightPriorities] = ..., 
                run_interval_hours: Optional[float] = ..., 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        async def update(
                self, 
                monitor_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        async def update(
                self, 
                monitor_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        async def update_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                *, 
                content_type: str = "application/merge-patch+json", 
                status: Optional[Union[str, AgentInsightStatus]] = ..., 
                **kwargs: Any
            ) -> AgentInsight: ...

        @overload
        async def update_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsight: ...

        @overload
        async def update_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsight: ...


    class azure.ai.projects.aio.operations.AgentsOperations(GeneratedAgentsOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_optimization_job(
                self, 
                job: AgentOptimizationJob, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncAgentOptimizationLROPoller: ...

        @overload
        async def begin_create_optimization_job(
                self, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncAgentOptimizationLROPoller: ...

        @overload
        async def begin_create_optimization_job(
                self, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncAgentOptimizationLROPoller: ...

        @distributed_trace_async
        async def cancel_optimization_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationJob: ...

        @distributed_trace_async
        async def create_from_prompt(
                self, 
                body: GenerateAgentRequest, 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        async def create_session(
                self, 
                agent_name: str, 
                *, 
                agent_session_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                version_indicator: VersionIndicator, 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @overload
        async def create_session(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @overload
        async def create_session(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @overload
        async def create_version(
                self, 
                agent_name: str, 
                *, 
                blueprint_reference: Optional[AgentBlueprintReference] = ..., 
                content_type: str = "application/json", 
                definition: AgentDefinition, 
                description: Optional[str] = ..., 
                draft: Optional[bool] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        async def create_version(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        async def create_version(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @distributed_trace_async
        async def create_version_from_code(
                self, 
                agent_name: str, 
                *, 
                code: IO[bytes], 
                code_zip_sha256: Optional[str] = ..., 
                definition: HostedAgentDefinition, 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        async def create_version_from_manifest(
                self, 
                agent_name: str, 
                *, 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                manifest_id: str, 
                metadata: Optional[dict[str, str]] = ..., 
                parameter_values: dict[str, Any], 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        async def create_version_from_manifest(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        async def create_version_from_manifest(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @distributed_trace_async
        async def delete(
                self, 
                agent_name: str, 
                *, 
                force: Optional[bool] = ..., 
                **kwargs: Any
            ) -> DeleteAgentResponse: ...

        @distributed_trace_async
        async def delete_optimization_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_session(
                self, 
                agent_name: str, 
                session_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                *, 
                path: str, 
                recursive: Optional[bool] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_version(
                self, 
                agent_name: str, 
                agent_version: str, 
                *, 
                force: Optional[bool] = ..., 
                **kwargs: Any
            ) -> DeleteAgentVersionResponse: ...

        @distributed_trace_async
        async def disable(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def download_code(
                self, 
                agent_name: str, 
                *, 
                agent_version: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def download_optimization_job_file(
                self, 
                job_id: str, 
                *, 
                candidate_id: Optional[str] = ..., 
                path: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def download_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                *, 
                path: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def enable(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def estimate_optimization_job(
                self, 
                inputs: AgentOptimizationEstimateInputs, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentOptimizationEstimateResult: ...

        @overload
        async def estimate_optimization_job(
                self, 
                inputs: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentOptimizationEstimateResult: ...

        @overload
        async def estimate_optimization_job(
                self, 
                inputs: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentOptimizationEstimateResult: ...

        @distributed_trace_async
        async def get(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> AgentDetails: ...

        @distributed_trace_async
        async def get_authorization(
                self, 
                agent_name: str, 
                connection: str, 
                **kwargs: Any
            ) -> ConnectionAuthorization: ...

        @overload
        async def get_microsoft365_package(
                self, 
                agent_name: str, 
                *, 
                access_boundaries: Optional[List[Union[str, ActivityProtocolAccessBoundary]]] = ..., 
                agent_display_name: Optional[str] = ..., 
                app_version: Optional[str] = ..., 
                bot_service_arm_id: Optional[str] = ..., 
                can_respond_without_mention: Optional[bool] = ..., 
                color_icon_base64: Optional[str] = ..., 
                content_type: str = "application/json", 
                developer_name: Optional[str] = ..., 
                developer_website_url: Optional[str] = ..., 
                full_description: Optional[str] = ..., 
                optional_permission_scopes: Optional[List[Microsoft365PermissionScopes]] = ..., 
                outline_icon_base64: Optional[str] = ..., 
                privacy_url: Optional[str] = ..., 
                publish_as_autopilot: Optional[bool] = ..., 
                publish_scope: Union[str, Microsoft365PublishScope], 
                short_description: Optional[str] = ..., 
                terms_of_use_url: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @overload
        async def get_microsoft365_package(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @overload
        async def get_microsoft365_package(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def get_microsoft365_publish_defaults(
                self, 
                agent_name: str, 
                *, 
                publish_as_digital_worker: Optional[bool] = ..., 
                **kwargs: Any
            ) -> Microsoft365PublishDefaults: ...

        @distributed_trace_async
        async def get_optimization_candidate(
                self, 
                job_id: str, 
                candidate_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationCandidate: ...

        @distributed_trace_async
        async def get_optimization_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationJob: ...

        @distributed_trace_async
        async def get_session(
                self, 
                agent_name: str, 
                session_id: str, 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @distributed_trace_async
        async def get_session_log_stream(
                self, 
                agent_name: str, 
                agent_version: str, 
                session_id: str, 
                **kwargs: Any
            ) -> SessionLogEvent: ...

        @distributed_trace_async
        async def get_version(
                self, 
                agent_name: str, 
                agent_version: str, 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @distributed_trace_async
        async def grant_authorization(
                self, 
                agent_name: str, 
                connection: str, 
                **kwargs: Any
            ) -> ConnectionAuthorization: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                kind: Optional[Union[str, AgentKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentDetails]: ...

        @distributed_trace
        def list_optimization_candidates(
                self, 
                job_id: str, 
                *, 
                before: Optional[str] = ..., 
                expand: Optional[List[Union[str, AgentOptimizationCandidateExpand]]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentOptimizationCandidate]: ...

        @distributed_trace
        def list_optimization_jobs(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, JobStatus]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentOptimizationJob]: ...

        @distributed_trace
        def list_session_files(
                self, 
                agent_name: str, 
                session_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                path: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SessionDirectoryEntry]: ...

        @distributed_trace
        def list_sessions(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentSessionResource]: ...

        @distributed_trace
        def list_versions(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                include_drafts: Optional[bool] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentVersionDetails]: ...

        @distributed_trace_async
        async def promote_optimization_candidate(
                self, 
                job_id: str, 
                candidate_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationCandidate: ...

        @overload
        async def publish_to_microsoft365(
                self, 
                agent_name: str, 
                *, 
                access_boundaries: Optional[List[Union[str, ActivityProtocolAccessBoundary]]] = ..., 
                agent_display_name: Optional[str] = ..., 
                app_version: Optional[str] = ..., 
                bot_service_arm_id: Optional[str] = ..., 
                can_respond_without_mention: Optional[bool] = ..., 
                color_icon_base64: Optional[str] = ..., 
                content_type: str = "application/json", 
                developer_name: Optional[str] = ..., 
                developer_website_url: Optional[str] = ..., 
                full_description: Optional[str] = ..., 
                optional_permission_scopes: Optional[List[Microsoft365PermissionScopes]] = ..., 
                outline_icon_base64: Optional[str] = ..., 
                privacy_url: Optional[str] = ..., 
                publish_as_autopilot: Optional[bool] = ..., 
                publish_scope: Union[str, Microsoft365PublishScope], 
                short_description: Optional[str] = ..., 
                terms_of_use_url: Optional[str] = ..., 
                **kwargs: Any
            ) -> Microsoft365PublishResult: ...

        @overload
        async def publish_to_microsoft365(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Microsoft365PublishResult: ...

        @overload
        async def publish_to_microsoft365(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Microsoft365PublishResult: ...

        @distributed_trace_async
        async def revoke_authorization(
                self, 
                agent_name: str, 
                connection: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def stop_session(
                self, 
                agent_name: str, 
                session_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def unpublish_from_microsoft365(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def update_details(
                self, 
                agent_name: str, 
                *, 
                agent_card: Optional[AgentCard] = ..., 
                agent_endpoint: Optional[AgentEndpointConfig] = ..., 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        async def update_details(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        async def update_details(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        async def upload_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                content: bytes, 
                *, 
                content_type: str = "application/octet-stream", 
                path: str, 
                **kwargs: Any
            ) -> SessionFileWriteResult: ...

        @overload
        async def upload_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                content: IO[bytes], 
                *, 
                content_type: str = "application/octet-stream", 
                path: str, 
                **kwargs: Any
            ) -> SessionFileWriteResult: ...


    class azure.ai.projects.aio.operations.AsyncBetaLive:

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...

        def connect(
                self, 
                *, 
                agent_name: str, 
                agent_version: Optional[str] = ..., 
                api_version: Optional[str] = ..., 
                connection_url: Optional[str] = ..., 
                credential_scopes: Optional[list[str]] = ..., 
                extra_headers: Optional[Mapping[str, str]] = ..., 
                extra_query: Optional[Mapping[str, str]] = ..., 
                store: Optional[bool] = ..., 
                structured_inputs: Optional[Mapping[str, Any]] = ..., 
                **kwargs: Any
            ) -> AsyncBetaLiveConnectionManager: ...


    class azure.ai.projects.aio.operations.AsyncBetaLiveConnection(_BaseWebSocketConnection[LiveServerEvent, LiveClientEvent]): implements AsyncContextManager 
        property closed: bool    # Read-only

        def __aiter__(self) -> AsyncIterator[LiveServerEvent]: ...

        def __init__(
                self, 
                connection: ClientWebSocketResponse, 
                session: ClientSession
            ) -> None: ...

        def __repr__(self) -> str: ...

        async def close(
                self, 
                *, 
                code: int = 1000, 
                reason: str = ""
            ) -> None: ...

        async def recv(self) -> LiveServerEvent: ...

        async def send(self, event: LiveClientEvent) -> None: ...


    class azure.ai.projects.aio.operations.AsyncBetaLiveConnectionManager(_BaseWebSocketConnectionManager[AsyncBetaLiveConnection]): implements AsyncContextManager 

        def __init__(
                self, 
                *, 
                agent_version: Optional[str] = ..., 
                store: Optional[bool] = ..., 
                **kwargs: Any
            ) -> None: ...

        async def enter(self) -> AsyncBetaLiveConnection: ...


    class azure.ai.projects.aio.operations.AsyncRealtime:

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...

        def connect(
                self, 
                *, 
                agent_name: str, 
                agent_session_id: Optional[str] = ..., 
                api_version: Optional[str] = ..., 
                connection_url: Optional[str] = ..., 
                credential_scopes: Optional[List[str]] = ..., 
                extra_headers: Optional[Mapping[str, str]] = ..., 
                extra_query: Optional[Mapping[str, str]] = ..., 
                structured_inputs: Optional[Mapping[str, Any]] = ..., 
                transport: Optional[Union[str, VoiceAgentTransport]] = ..., 
                **kwargs: Any
            ) -> AsyncRealtimeConnectionManager: ...


    class azure.ai.projects.aio.operations.AsyncRealtimeConnection(_BaseWebSocketConnection[ServerEvent, ClientEvent]): implements AsyncContextManager 
        property closed: bool    # Read-only

        def __aiter__(self) -> AsyncIterator[ServerEvent]: ...

        def __init__(
                self, 
                connection: ClientWebSocketResponse, 
                session: ClientSession
            ) -> None: ...

        def __repr__(self) -> str: ...

        async def close(
                self, 
                *, 
                code: int = 1000, 
                reason: str = ""
            ) -> None: ...

        async def recv(self) -> ServerEvent: ...

        async def send(self, event: ClientEvent) -> None: ...


    class azure.ai.projects.aio.operations.AsyncRealtimeConnectionManager(_BaseWebSocketConnectionManager[AsyncRealtimeConnection]): implements AsyncContextManager 

        def __init__(
                self, 
                *, 
                agent_name: str, 
                agent_session_id: Optional[str] = ..., 
                allow_preview: bool = False, 
                api_version: str, 
                connection_url: Optional[str] = ..., 
                credential: AsyncTokenCredential, 
                credential_scopes: List[str], 
                endpoint: str, 
                extra_headers: Optional[Mapping[str, str]] = ..., 
                extra_query: Optional[Mapping[str, str]] = ..., 
                structured_inputs: Optional[Mapping[str, Any]] = ..., 
                transport: Optional[Union[str, VoiceAgentTransport]] = ..., 
                **kwargs: Any
            ) -> None: ...

        async def enter(self) -> AsyncRealtimeConnection: ...


    class azure.ai.projects.aio.operations.BetaEvaluationTaxonomiesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create(
                self, 
                name: str, 
                taxonomy: EvaluationTaxonomy, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        async def create(
                self, 
                name: str, 
                taxonomy: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        async def create(
                self, 
                name: str, 
                taxonomy: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @distributed_trace
        def list(
                self, 
                *, 
                input_name: Optional[str] = ..., 
                input_type: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluationTaxonomy]: ...

        @overload
        async def update(
                self, 
                name: str, 
                taxonomy: EvaluationTaxonomy, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        async def update(
                self, 
                name: str, 
                taxonomy: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        async def update(
                self, 
                name: str, 
                taxonomy: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...


    class azure.ai.projects.aio.operations.BetaInsightsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def generate(
                self, 
                insight: Insight, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Insight: ...

        @overload
        async def generate(
                self, 
                insight: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Insight: ...

        @overload
        async def generate(
                self, 
                insight: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Insight: ...

        @distributed_trace_async
        async def get(
                self, 
                insight_id: str, 
                *, 
                include_coordinates: Optional[bool] = ..., 
                **kwargs: Any
            ) -> Insight: ...

        @distributed_trace
        def list(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                eval_id: Optional[str] = ..., 
                include_coordinates: Optional[bool] = ..., 
                run_id: Optional[str] = ..., 
                type: Optional[Union[str, InsightType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[Insight]: ...


    class azure.ai.projects.aio.operations.BetaMemoryStoresOperations(GenerateBetaMemoryStoresOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_update_memories(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                items: Optional[Union[str, ResponseInputParam]] = ..., 
                previous_update_id: Optional[str] = ..., 
                scope: str, 
                update_delay: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncUpdateMemoriesLROPoller: ...

        @overload
        async def begin_update_memories(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncUpdateMemoriesLROPoller: ...

        @overload
        async def begin_update_memories(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncUpdateMemoriesLROPoller: ...

        @overload
        async def create(
                self, 
                *, 
                content_type: str = "application/json", 
                definition: MemoryStoreDefinition, 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                name: str, 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        async def create(
                self, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        async def create(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        async def create_memory(
                self, 
                name: str, 
                *, 
                content: str, 
                content_type: str = "application/json", 
                kind: Union[str, MemoryItemKind], 
                scope: str, 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        async def create_memory(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        async def create_memory(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> DeleteMemoryStoreResult: ...

        @distributed_trace_async
        async def delete_memory(
                self, 
                name: str, 
                memory_id: str, 
                **kwargs: Any
            ) -> DeleteMemoryResult: ...

        @overload
        async def delete_scope(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                scope: str, 
                **kwargs: Any
            ) -> MemoryStoreDeleteScopeResult: ...

        @overload
        async def delete_scope(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDeleteScopeResult: ...

        @overload
        async def delete_scope(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDeleteScopeResult: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @distributed_trace_async
        async def get_memory(
                self, 
                name: str, 
                memory_id: str, 
                **kwargs: Any
            ) -> MemoryItem: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[MemoryStoreDetails]: ...

        @overload
        def list_memories(
                self, 
                name: str, 
                *, 
                before: Optional[str] = ..., 
                content_type: str = "application/json", 
                kind: Optional[Union[str, MemoryItemKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                scope: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MemoryItem]: ...

        @overload
        def list_memories(
                self, 
                name: str, 
                body: JSON, 
                *, 
                before: Optional[str] = ..., 
                content_type: str = "application/json", 
                kind: Optional[Union[str, MemoryItemKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[MemoryItem]: ...

        @overload
        def list_memories(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                before: Optional[str] = ..., 
                content_type: str = "application/json", 
                kind: Optional[Union[str, MemoryItemKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[MemoryItem]: ...

        @overload
        async def search_memories(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                items: Optional[Union[str, ResponseInputParam]] = ..., 
                options: Optional[MemorySearchOptions] = ..., 
                previous_search_id: Optional[str] = ..., 
                scope: str, 
                **kwargs: Any
            ) -> MemoryStoreSearchResult: ...

        @overload
        async def search_memories(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreSearchResult: ...

        @overload
        async def search_memories(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreSearchResult: ...

        @overload
        async def update(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        async def update(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        async def update(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        async def update_memory(
                self, 
                name: str, 
                memory_id: str, 
                *, 
                content: str, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        async def update_memory(
                self, 
                name: str, 
                memory_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        async def update_memory(
                self, 
                name: str, 
                memory_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...


    class azure.ai.projects.aio.operations.BetaModelsOperations(BetaModelsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create(
                self, 
                *, 
                base_model: Optional[str] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                polling_interval: float = 2.0, 
                polling_timeout: float = 300.0, 
                source: Union[str, PathLike[str]], 
                tags: Optional[dict[str, str]] = ..., 
                version: str, 
                wait_for_commit: Literal[True] = True, 
                weight_type: Optional[str] = ..., 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        async def create(
                self, 
                *, 
                base_model: Optional[str] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                polling_interval: float = 2.0, 
                polling_timeout: float = 300.0, 
                source: Union[str, PathLike[str]], 
                tags: Optional[dict[str, str]] = ..., 
                version: str, 
                wait_for_commit: Literal[False], 
                weight_type: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        async def get_credentials(
                self, 
                name: str, 
                version: str, 
                credential_request: ModelCredentialRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @overload
        async def get_credentials(
                self, 
                name: str, 
                version: str, 
                credential_request: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @overload
        async def get_credentials(
                self, 
                name: str, 
                version: str, 
                credential_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[ModelVersion]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ModelVersion]: ...

        @overload
        async def pending_create_version(
                self, 
                name: str, 
                version: str, 
                model_version: ModelVersion, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> CreateAsyncResponse: ...

        @overload
        async def pending_create_version(
                self, 
                name: str, 
                version: str, 
                model_version: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> CreateAsyncResponse: ...

        @overload
        async def pending_create_version(
                self, 
                name: str, 
                version: str, 
                model_version: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> CreateAsyncResponse: ...

        @overload
        async def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: ModelPendingUploadRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ModelPendingUploadResponse: ...

        @overload
        async def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ModelPendingUploadResponse: ...

        @overload
        async def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ModelPendingUploadResponse: ...

        @overload
        async def update(
                self, 
                name: str, 
                version: str, 
                model_version_update: UpdateModelVersionRequest, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        async def update(
                self, 
                name: str, 
                version: str, 
                model_version_update: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        async def update(
                self, 
                name: str, 
                version: str, 
                model_version_update: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> ModelVersion: ...


    class azure.ai.projects.aio.operations.BetaOperations(GeneratedBetaOperations):
        evaluation_taxonomies: BetaEvaluationTaxonomiesOperations
        insights: BetaInsightsOperations
        memory_stores: BetaMemoryStoresOperations
        models: BetaModelsOperations
        red_teams: BetaRedTeamsOperations
        routines: BetaRoutinesOperations
        schedules: BetaSchedulesOperations
        training_jobs: BetaTrainingJobsOperations
        voice_agents: BetaVoiceAgentsOperations

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.aio.operations.BetaRedTeamsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create(
                self, 
                red_team: RedTeam, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> RedTeam: ...

        @overload
        async def create(
                self, 
                red_team: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> RedTeam: ...

        @overload
        async def create(
                self, 
                red_team: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> RedTeam: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> RedTeam: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[RedTeam]: ...


    class azure.ai.projects.aio.operations.BetaRoutinesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                routine_name: str, 
                *, 
                action: Optional[RoutineAction] = ..., 
                authorization: Optional[RoutineAuthorization] = ..., 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                enabled: Optional[bool] = ..., 
                triggers: Optional[dict[str, RoutineTrigger]] = ..., 
                **kwargs: Any
            ) -> Routine: ...

        @overload
        async def create_or_update(
                self, 
                routine_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Routine: ...

        @overload
        async def create_or_update(
                self, 
                routine_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Routine: ...

        @distributed_trace_async
        async def delete(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def disable(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> Routine: ...

        @overload
        async def dispatch(
                self, 
                routine_name: str, 
                *, 
                content_type: str = "application/json", 
                payload: Optional[RoutineDispatchPayload] = ..., 
                **kwargs: Any
            ) -> DispatchRoutineResult: ...

        @overload
        async def dispatch(
                self, 
                routine_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DispatchRoutineResult: ...

        @overload
        async def dispatch(
                self, 
                routine_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DispatchRoutineResult: ...

        @distributed_trace_async
        async def enable(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> Routine: ...

        @distributed_trace_async
        async def get(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> Routine: ...

        @distributed_trace
        def list(
                self, 
                *, 
                after: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[Routine]: ...

        @distributed_trace
        def list_runs(
                self, 
                routine_name: str, 
                *, 
                after: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[RoutineRun]: ...


    class azure.ai.projects.aio.operations.BetaSchedulesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                schedule_id: str, 
                schedule: Schedule, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Schedule: ...

        @overload
        async def create_or_update(
                self, 
                schedule_id: str, 
                schedule: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Schedule: ...

        @overload
        async def create_or_update(
                self, 
                schedule_id: str, 
                schedule: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Schedule: ...

        @distributed_trace_async
        async def delete(
                self, 
                schedule_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                schedule_id: str, 
                **kwargs: Any
            ) -> Schedule: ...

        @distributed_trace_async
        async def get_run(
                self, 
                schedule_id: str, 
                run_id: str, 
                **kwargs: Any
            ) -> ScheduleRun: ...

        @distributed_trace
        def list(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                type: Optional[Union[str, ScheduleTaskType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[Schedule]: ...

        @distributed_trace
        def list_runs(
                self, 
                schedule_id: str, 
                *, 
                enabled: Optional[bool] = ..., 
                type: Optional[Union[str, ScheduleTaskType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[ScheduleRun]: ...


    class azure.ai.projects.aio.operations.BetaTrainingJobsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def cancel(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                training_job: TrainingJob, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TrainingJob: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                training_job: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TrainingJob: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                training_job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TrainingJob: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> TrainingJob: ...

        @distributed_trace_async
        async def get_artifact_content_information(
                self, 
                name: str, 
                *, 
                path: str, 
                **kwargs: Any
            ) -> TrainingJobArtifactContentInformation: ...

        @distributed_trace
        def list(
                self, 
                *, 
                job_type: Optional[Union[str, TrainingJobType]] = ..., 
                list_view_type: Optional[Union[str, TrainingJobListViewType]] = ..., 
                properties: Optional[str] = ..., 
                tag: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TrainingJob]: ...

        @distributed_trace
        def list_artifacts(
                self, 
                name: str, 
                *, 
                max_page_size: Optional[int] = ..., 
                path: Optional[str] = ..., 
                skip_token: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TrainingJobArtifact]: ...


    class azure.ai.projects.aio.operations.BetaVoiceAgentsLiveConversationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def delete(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def download_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def download_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def get(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceAgentLiveConversation: ...

        @distributed_trace_async
        async def get_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceRecording: ...

        @distributed_trace_async
        async def get_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceAudioItem: ...

        @distributed_trace_async
        async def get_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceAgentLiveConversationItem: ...

        @distributed_trace
        def list(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[VoiceAgentLiveConversation]: ...

        @distributed_trace
        def list_items(
                self, 
                agent_name: str, 
                conversation_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[VoiceAgentLiveConversationItem]: ...


    class azure.ai.projects.aio.operations.BetaVoiceAgentsOperations(GeneratedBetaVoiceAgentsOperations):
        live: AsyncBetaLive
        live_conversations: BetaVoiceAgentsLiveConversationsOperations
        telephony: BetaVoiceAgentsTelephonyOperations

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.aio.operations.BetaVoiceAgentsTelephonyOperations(GeneratedBetaVoiceAgentsTelephonyOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        async def begin_cancel(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[TelephonyCampaign]: ...

        @overload
        async def begin_create(
                self, 
                agent_name: str, 
                campaign_name: str, 
                campaign: TelephonyCampaign, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[TelephonyCampaign]: ...

        @overload
        async def begin_create(
                self, 
                agent_name: str, 
                campaign_name: str, 
                campaign: JSON, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[TelephonyCampaign]: ...

        @overload
        async def begin_create(
                self, 
                agent_name: str, 
                campaign_name: str, 
                campaign: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[TelephonyCampaign]: ...

        async def begin_delete(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def get(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> TelephonyCampaign: ...

        @distributed_trace_async
        async def get_operation(
                self, 
                agent_name: str, 
                campaign_name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> TelephonyCampaignOperation: ...

        @distributed_trace
        def list(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, TelephonyCampaignStatus]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TelephonyCampaign]: ...

        @distributed_trace
        def list_validation_errors(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TelephonyCampaignValidationError]: ...


    class azure.ai.projects.aio.operations.ConnectionsOperations(ConnectionsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                *, 
                include_credentials: Optional[bool] = False, 
                **kwargs: Any
            ) -> Connection: ...

        @distributed_trace_async
        async def get_default(
                self, 
                connection_type: Union[str, ConnectionType], 
                *, 
                include_credentials: Optional[bool] = False, 
                **kwargs: Any
            ) -> Connection: ...

        @distributed_trace
        def list(
                self, 
                *, 
                connection_type: Optional[Union[str, ConnectionType]] = ..., 
                default_connection: Optional[bool] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[Connection]: ...


    class azure.ai.projects.aio.operations.DatasetsOperations(_DatasetsOperationsWithGeneration):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_generation_job(
                self, 
                job: DataGenerationJobInputs, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncDatasetGenerationLROPoller: ...

        @overload
        async def begin_create_generation_job(
                self, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncDatasetGenerationLROPoller: ...

        @overload
        async def begin_create_generation_job(
                self, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncDatasetGenerationLROPoller: ...

        @distributed_trace_async
        async def cancel_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> DataGenerationJob: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                version: str, 
                dataset_version: DatasetVersion, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                version: str, 
                dataset_version: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                version: str, 
                dataset_version: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @distributed_trace_async
        async def get_credentials(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @distributed_trace_async
        async def get_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> DataGenerationJob: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[DatasetVersion]: ...

        @distributed_trace
        def list_generation_jobs(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[DataGenerationJob]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[DatasetVersion]: ...

        @overload
        async def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: PendingUploadRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PendingUploadResponse: ...

        @overload
        async def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PendingUploadResponse: ...

        @overload
        async def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PendingUploadResponse: ...

        @distributed_trace_async
        async def upload_file(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                file_path: str, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> FileDatasetVersion: ...

        @distributed_trace_async
        async def upload_folder(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                file_pattern: Optional[Pattern] = ..., 
                folder: str, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> FolderDatasetVersion: ...


    class azure.ai.projects.aio.operations.DeploymentsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> Deployment: ...

        @distributed_trace
        def list(
                self, 
                *, 
                deployment_type: Optional[Union[str, DeploymentType]] = ..., 
                model_name: Optional[str] = ..., 
                model_publisher: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[Deployment]: ...


    class azure.ai.projects.aio.operations.EvaluationRulesOperations(GeneratedEvaluationRulesOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                id: str, 
                evaluation_rule: EvaluationRule, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @overload
        async def create_or_update(
                self, 
                id: str, 
                evaluation_rule: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @overload
        async def create_or_update(
                self, 
                id: str, 
                evaluation_rule: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @distributed_trace_async
        async def delete(
                self, 
                id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                id: str, 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @distributed_trace
        def list(
                self, 
                *, 
                action_type: Optional[Union[str, EvaluationRuleActionType]] = ..., 
                agent_name: Optional[str] = ..., 
                enabled: Optional[bool] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluationRule]: ...


    class azure.ai.projects.aio.operations.EvaluatorsOperations(EvaluatorsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_generation_job(
                self, 
                job: EvaluatorGenerationInputs, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncEvaluatorGenerationLROPoller: ...

        @overload
        async def begin_create_generation_job(
                self, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncEvaluatorGenerationLROPoller: ...

        @overload
        async def begin_create_generation_job(
                self, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncEvaluatorGenerationLROPoller: ...

        @distributed_trace_async
        async def cancel_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> EvaluatorGenerationJob: ...

        @overload
        async def create_version(
                self, 
                name: str, 
                evaluator_version: EvaluatorVersion, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        async def create_version(
                self, 
                name: str, 
                evaluator_version: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        async def create_version(
                self, 
                name: str, 
                evaluator_version: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @distributed_trace_async
        async def delete_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> EvaluatorGenerationJob: ...

        @distributed_trace_async
        async def get_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @distributed_trace
        def list(
                self, 
                *, 
                limit: Optional[int] = ..., 
                type: Optional[Union[Literal[builtin], Literal[custom], Literal[all], str]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluatorVersion]: ...

        @distributed_trace
        def list_generation_jobs(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluatorGenerationJob]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                *, 
                limit: Optional[int] = ..., 
                type: Optional[Union[Literal[builtin], Literal[custom], Literal[all], str]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluatorVersion]: ...

        @overload
        async def update_version(
                self, 
                name: str, 
                version: str, 
                evaluator_version: EvaluatorVersion, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        async def update_version(
                self, 
                name: str, 
                version: str, 
                evaluator_version: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        async def update_version(
                self, 
                name: str, 
                version: str, 
                evaluator_version: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...


    class azure.ai.projects.aio.operations.IndexesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                version: str, 
                index: Index, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> Index: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                version: str, 
                index: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> Index: ...

        @overload
        async def create_or_update(
                self, 
                name: str, 
                version: str, 
                index: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> Index: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> Index: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[Index]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Index]: ...


    class azure.ai.projects.aio.operations.SkillsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                default: Optional[bool] = ..., 
                inline_content: Optional[SkillInlineContent] = ..., 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        async def create(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        async def create(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        async def create_from_files(
                self, 
                name: str, 
                content: CreateSkillVersionFromFilesBody, 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        async def create_from_files(
                self, 
                name: str, 
                content: JSON, 
                **kwargs: Any
            ) -> SkillVersion: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> DeleteSkillResult: ...

        @distributed_trace_async
        async def delete_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> DeleteSkillVersionResult: ...

        @distributed_trace_async
        async def download(
                self, 
                name: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def download_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SkillDetails: ...

        @distributed_trace_async
        async def get_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> SkillVersion: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SkillDetails]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SkillVersion]: ...

        @overload
        async def update(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                default_version: str, 
                **kwargs: Any
            ) -> SkillDetails: ...

        @overload
        async def update(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillDetails: ...

        @overload
        async def update(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillDetails: ...


    class azure.ai.projects.aio.operations.TelemetryOperations:

        def __init__(self, outer_instance: AIProjectClient) -> None: ...

        @distributed_trace_async
        async def get_application_insights_connection_string(self) -> str: ...


    class azure.ai.projects.aio.operations.ToolboxesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_version(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                policies: Optional[ToolboxPolicies] = ..., 
                skills: Optional[List[ToolboxSkill]] = ..., 
                tools: List[ToolboxTool], 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @overload
        async def create_version(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @overload
        async def create_version(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @distributed_trace_async
        async def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> ToolboxObject: ...

        @distributed_trace_async
        async def get_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @distributed_trace_async
        async def invoke_latest_toolbox_mcp(
                self, 
                name: str, 
                request: dict[str, Any], 
                **kwargs: Any
            ) -> Any: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[ToolboxObject]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[ToolboxVersionObject]: ...

        @overload
        async def update(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                default_version: str, 
                **kwargs: Any
            ) -> ToolboxObject: ...

        @overload
        async def update(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxObject: ...

        @overload
        async def update(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxObject: ...


    class azure.ai.projects.aio.operations.VoiceAgentsConversationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def delete(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def download_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def download_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def download_generated_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> AsyncIterator[bytes]: ...

        @distributed_trace_async
        async def get(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceConversation: ...

        @distributed_trace_async
        async def get_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceRecording: ...

        @distributed_trace_async
        async def get_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceAudioItem: ...

        @distributed_trace_async
        async def get_generated_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceGeneratedAudioItem: ...

        @distributed_trace_async
        async def get_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> RealtimeConversationItem: ...

        @distributed_trace_async
        async def get_response(
                self, 
                agent_name: str, 
                conversation_id: str, 
                response_id: str, 
                **kwargs: Any
            ) -> VoiceResponse: ...

        @distributed_trace
        def list(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[VoiceConversation]: ...

        @distributed_trace
        def list_items(
                self, 
                agent_name: str, 
                conversation_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[RealtimeConversationItem]: ...

        @distributed_trace
        def list_response_items(
                self, 
                agent_name: str, 
                conversation_id: str, 
                response_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[RealtimeConversationItem]: ...

        @distributed_trace
        def list_responses(
                self, 
                agent_name: str, 
                conversation_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[VoiceResponse]: ...


    class azure.ai.projects.aio.operations.VoiceAgentsOperations(GeneratedVoiceAgentsOperations):
        conversations: VoiceAgentsConversationsOperations
        realtime: AsyncRealtime
        telephony: VoiceAgentsTelephonyOperations

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.aio.operations.VoiceAgentsTelephonyOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def cancel_call_job(
                self, 
                agent_name: str, 
                call_job_id: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @overload
        async def create_binding(
                self, 
                agent_name: str, 
                binding: TelephonyBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        async def create_binding(
                self, 
                agent_name: str, 
                binding: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        async def create_binding(
                self, 
                agent_name: str, 
                binding: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        async def create_call_job(
                self, 
                agent_name: str, 
                job: TelephonyCallJobCreate, 
                *, 
                content_type: str = "application/json", 
                idempotency_key: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @overload
        async def create_call_job(
                self, 
                agent_name: str, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                idempotency_key: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @overload
        async def create_call_job(
                self, 
                agent_name: str, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                idempotency_key: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @distributed_trace_async
        async def delete_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_call_job(
                self, 
                agent_name: str, 
                call_job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def end_call(
                self, 
                agent_name: str, 
                call_id: str, 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @distributed_trace_async
        async def get_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @distributed_trace_async
        async def get_call(
                self, 
                agent_name: str, 
                call_id: str, 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @distributed_trace_async
        async def get_call_job(
                self, 
                agent_name: str, 
                call_job_id: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @distributed_trace_async
        async def get_transfer_targets(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @distributed_trace
        def list_bindings(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                provider: Optional[Union[str, TelephonyProvider]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TelephonyBindingListItem]: ...

        @distributed_trace
        def list_call_jobs(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                campaign_name: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, TelephonyCallJobStatus]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TelephonyCallJob]: ...

        @distributed_trace
        def list_calls(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                provider: Optional[Union[str, TelephonyProvider]] = ..., 
                started_after_time: Optional[datetime] = ..., 
                started_before_time: Optional[datetime] = ..., 
                status: Optional[Union[str, TelephonyCallStatus]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TelephonyCallSummary]: ...

        @overload
        async def replace_transfer_targets(
                self, 
                agent_name: str, 
                *, 
                content_type: str = "application/json", 
                etag: str, 
                match_condition: MatchConditions, 
                transfer_targets: List[TelephonyTransferTarget], 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @overload
        async def replace_transfer_targets(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @overload
        async def replace_transfer_targets(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @overload
        async def transfer_call(
                self, 
                agent_name: str, 
                call_id: str, 
                *, 
                content_type: str = "application/json", 
                target: str, 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @overload
        async def transfer_call(
                self, 
                agent_name: str, 
                call_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @overload
        async def transfer_call(
                self, 
                agent_name: str, 
                call_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @overload
        async def update_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                body: UpdateTelephonyBindingRequest, 
                *, 
                content_type: str = "application/merge-patch+json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        async def update_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        async def update_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyBinding: ...


namespace azure.ai.projects.models

    class azure.ai.projects.models.A2APreviewTool(Tool, discriminator='a2a_preview'):
        agent_card_path: Optional[str]
        base_url: Optional[str]
        project_connection_id: Optional[str]
        send_credentials_for_agent_card: Optional[bool]
        type: Literal[ToolType.A2A_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                agent_card_path: Optional[str] = ..., 
                base_url: Optional[str] = ..., 
                project_connection_id: Optional[str] = ..., 
                send_credentials_for_agent_card: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.A2APreviewToolboxTool(ToolboxTool, discriminator='a2a_preview'):
        agent_card_path: Optional[str]
        base_url: Optional[str]
        description: str
        name: str
        project_connection_id: Optional[str]
        send_credentials_for_agent_card: Optional[bool]
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.A2A_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                agent_card_path: Optional[str] = ..., 
                base_url: Optional[str] = ..., 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                project_connection_id: Optional[str] = ..., 
                send_credentials_for_agent_card: Optional[bool] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.A2AProtocolConfiguration(_Model):


    class azure.ai.projects.models.A2AProtocolVersion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        V1_0 = "1.0"


    class azure.ai.projects.models.A2ATool(Tool, discriminator='a2a'):
        a2a_version: Union[str, A2AProtocolVersion]
        agent_card_path: Optional[str]
        base_url: Optional[str]
        project_connection_id: Optional[str]
        send_credentials_for_agent_card: Optional[bool]
        type: Literal[ToolType.A2_A]

        @overload
        def __init__(
                self, 
                *, 
                a2a_version: Union[str, A2AProtocolVersion], 
                agent_card_path: Optional[str] = ..., 
                base_url: Optional[str] = ..., 
                project_connection_id: Optional[str] = ..., 
                send_credentials_for_agent_card: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.A2AToolboxTool(ToolboxTool, discriminator='a2a'):
        a2a_version: Union[str, A2AProtocolVersion]
        agent_card_path: Optional[str]
        base_url: Optional[str]
        description: str
        name: str
        project_connection_id: Optional[str]
        send_credentials_for_agent_card: Optional[bool]
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.A2_A]

        @overload
        def __init__(
                self, 
                *, 
                a2a_version: Union[str, A2AProtocolVersion], 
                agent_card_path: Optional[str] = ..., 
                base_url: Optional[str] = ..., 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                project_connection_id: Optional[str] = ..., 
                send_credentials_for_agent_card: Optional[bool] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AISearchIndexResource(_Model):
        filter: Optional[str]
        index_asset_id: Optional[str]
        index_name: Optional[str]
        project_connection_id: Optional[str]
        query_type: Optional[Union[str, AzureAISearchQueryType]]
        top_k: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                filter: Optional[str] = ..., 
                index_asset_id: Optional[str] = ..., 
                index_name: Optional[str] = ..., 
                project_connection_id: Optional[str] = ..., 
                query_type: Optional[Union[str, AzureAISearchQueryType]] = ..., 
                top_k: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AccessBoundaryAuthorizationScheme(AgentEndpointAuthorizationScheme, discriminator='AccessBoundary'):
        read: ReadAccessPolicy
        type: Literal[AgentEndpointAuthorizationSchemeType.ACCESS_BOUNDARY]

        @overload
        def __init__(
                self, 
                *, 
                read: ReadAccessPolicy
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ActivityProtocolAccessBoundary(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        READ1_ON1_ALLOWLISTED = "read.1on1.allowlisted"
        READ1_ON1_DEVELOPERS = "read.1on1.developers"
        READ1_ON1_MANAGER = "read.1on1.manager"
        READ1_ON1_TENANT = "read.1on1.tenant"
        READ_GROUP_ALLOWLISTED = "read.group.allowlisted"
        READ_GROUP_DEVELOPERS = "read.group.developers"
        READ_GROUP_MANAGER_INVITED = "read.group.manager-invited"
        READ_GROUP_MANAGER_PRESENT = "read.group.manager-present"
        READ_GROUP_TENANT = "read.group.tenant"
        WRITE1_ON1_ALLOWLISTED = "write.1on1.allowlisted"
        WRITE1_ON1_DEVELOPERS = "write.1on1.developers"
        WRITE1_ON1_MANAGER = "write.1on1.manager"
        WRITE1_ON1_TENANT = "write.1on1.tenant"
        WRITE_GROUP_ALLOWLISTED = "write.group.allowlisted"
        WRITE_GROUP_DEVELOPERS = "write.group.developers"
        WRITE_GROUP_MANAGER_INVITED = "write.group.manager-invited"
        WRITE_GROUP_MANAGER_PRESENT = "write.group.manager-present"
        WRITE_GROUP_TENANT = "write.group.tenant"


    class azure.ai.projects.models.ActivityProtocolConfiguration(_Model):
        access_boundaries: Optional[list[Union[str, ActivityProtocolAccessBoundary]]]
        enable_m365_public_endpoint: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enable_m365_public_endpoint: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentBlueprintReference(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentBlueprintReferenceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MANAGED_AGENT_IDENTITY_BLUEPRINT = "ManagedAgentIdentityBlueprint"


    class azure.ai.projects.models.AgentCard(_Model):
        description: Optional[str]
        skills: list[AgentCardSkill]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                skills: list[AgentCardSkill], 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentCardSkill(_Model):
        description: Optional[str]
        examples: Optional[list[str]]
        id: str
        name: str
        tags: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                examples: Optional[list[str]] = ..., 
                id: str, 
                name: str, 
                tags: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentClusterInsightRequest(InsightRequest, discriminator='AgentClusterInsight'):
        agent_name: str
        model_configuration: Optional[InsightModelConfiguration]
        type: Literal[InsightType.AGENT_CLUSTER_INSIGHT]

        @overload
        def __init__(
                self, 
                *, 
                agent_name: str, 
                model_configuration: Optional[InsightModelConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentClusterInsightResult(InsightResult, discriminator='AgentClusterInsight'):
        cluster_insight: ClusterInsightResult
        type: Literal[InsightType.AGENT_CLUSTER_INSIGHT]

        @overload
        def __init__(
                self, 
                *, 
                cluster_insight: ClusterInsightResult
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentDataGenerationJobSource(DataGenerationJobSource, discriminator='agent'):
        agent_name: str
        agent_version: Optional[str]
        description: str
        type: Literal[DataGenerationJobSourceType.AGENT]

        @overload
        def __init__(
                self, 
                *, 
                agent_name: str, 
                agent_version: Optional[str] = ..., 
                description: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentDefinition(_Model):
        kind: str
        rai_config: Optional[RaiConfig]

        @overload
        def __init__(
                self, 
                *, 
                kind: str, 
                rai_config: Optional[RaiConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentDetails(_Model):
        agent_card: Optional[AgentCard]
        agent_endpoint: Optional[AgentEndpointConfig]
        blueprint: Optional[AgentIdentity]
        blueprint_reference: Optional[AgentBlueprintReference]
        configuration_state: Union[str, AgentState]
        digital_worker_type: Optional[Union[str, DigitalWorkerType]]
        id: str
        instance_identity: Optional[AgentIdentity]
        name: str
        object: Literal[AgentObjectType.AGENT]
        state: Union[str, AgentState]
        state_source: Optional[Union[str, AgentStateSource]]
        versions: AgentObjectVersions

        @overload
        def __init__(
                self, 
                *, 
                agent_card: Optional[AgentCard] = ..., 
                agent_endpoint: Optional[AgentEndpointConfig] = ..., 
                digital_worker_type: Optional[Union[str, DigitalWorkerType]] = ..., 
                id: str, 
                name: str, 
                object: Literal[AgentObjectType.AGENT], 
                versions: AgentObjectVersions
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentEndpointAuthorizationScheme(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentEndpointAuthorizationSchemeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCESS_BOUNDARY = "AccessBoundary"
        BOT_SERVICE = "BotService"
        BOT_SERVICE_RBAC = "BotServiceRbac"
        BOT_SERVICE_TENANT = "BotServiceTenant"
        ENTRA = "Entra"


    class azure.ai.projects.models.AgentEndpointConfig(_Model):
        authorization_schemes: Optional[list[AgentEndpointAuthorizationScheme]]
        protocol_configuration: Optional[ProtocolConfiguration]
        publish_approval_status: Optional[Union[str, PublishApprovalStatus]]
        version_selector: Optional[VersionSelector]

        @overload
        def __init__(
                self, 
                *, 
                authorization_schemes: Optional[list[AgentEndpointAuthorizationScheme]] = ..., 
                protocol_configuration: Optional[ProtocolConfiguration] = ..., 
                version_selector: Optional[VersionSelector] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentEndpointProtocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        A2A = "a2a"
        ACTIVITY = "activity"
        INVOCATIONS = "invocations"
        INVOCATIONS_WS = "invocations_ws"
        MCP = "mcp"
        RESPONSES = "responses"
        VOICE = "voice"
        VOICE_CONVERSATION_ENGINE = "voice_conversation_engine"


    class azure.ai.projects.models.AgentEvaluatorGenerationJobSource(EvaluatorGenerationJobSource, discriminator='agent'):
        agent_name: str
        agent_version: Optional[str]
        description: Optional[str]
        type: Literal[EvaluatorGenerationJobSourceType.AGENT]

        @overload
        def __init__(
                self, 
                *, 
                agent_name: str, 
                agent_version: Optional[str] = ..., 
                description: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentFilterTraceSource(TraceSource, discriminator='agent_filter'):
        agent_id: Optional[str]
        agent_name: Optional[str]
        agent_version: Optional[str]
        end_time: Optional[datetime]
        filter_strategy: Optional[Union[str, FilterStrategyType]]
        max_traces: Optional[int]
        start_time: Optional[datetime]
        type: Literal[TraceSourceType.AGENT_FILTER]

        @overload
        def __init__(
                self, 
                *, 
                agent_id: Optional[str] = ..., 
                agent_name: Optional[str] = ..., 
                agent_version: Optional[str] = ..., 
                end_time: Optional[datetime] = ..., 
                filter_strategy: Optional[Union[str, FilterStrategyType]] = ..., 
                max_traces: Optional[int] = ..., 
                start_time: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentHarness(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentIdentity(_Model):
        client_id: str
        principal_id: str
        status: Optional[Union[str, AgentIdentityStatus]]

        @overload
        def __init__(
                self, 
                *, 
                client_id: str, 
                principal_id: str, 
                status: Optional[Union[str, AgentIdentityStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentIdentityStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "active"
        DISABLED = "disabled"


    class azure.ai.projects.models.AgentInsight(_Model):
        agent_name: str
        agent_version: str
        category: str
        created_at: datetime
        description: str
        details: Optional[AgentInsightDetails]
        id: str
        monitor_id: str
        severity: Union[str, AgentInsightSeverity]
        status: Union[str, AgentInsightStatus]
        title: str
        trace_count: int
        updated_at: datetime


    class azure.ai.projects.models.AgentInsightDetails(_Model):
        highlighted_traces: list[AgentInsightHighlightedTrace]
        linked_traces: list[AgentInsightLinkedTrace]
        recommended_actions: AgentInsightRecommendedAction

        @overload
        def __init__(
                self, 
                *, 
                highlighted_traces: list[AgentInsightHighlightedTrace], 
                linked_traces: list[AgentInsightLinkedTrace], 
                recommended_actions: AgentInsightRecommendedAction
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightEstimatedCost(_Model):
        amount: float
        currency: Literal["USD"]

        @overload
        def __init__(
                self, 
                *, 
                amount: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightHighlightedTrace(_Model):
        duration_ms: timedelta
        summary: str
        timestamp: datetime
        total_tokens: Optional[int]
        trace_id: str

        @overload
        def __init__(
                self, 
                *, 
                duration_ms: timedelta, 
                summary: str, 
                timestamp: datetime, 
                total_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightLinkedTrace(_Model):
        timestamp: datetime
        trace_id: str


    class azure.ai.projects.models.AgentInsightMonitor(_Model):
        agent_name: str
        agent_summary: Optional[AgentInsightSummary]
        enabled: bool
        estimated_cost: Optional[AgentInsightEstimatedCost]
        id: str
        model_deployment_name: str
        next_scheduled_run_at: Optional[datetime]
        priorities: Optional[AgentInsightPrioritiesRead]
        run_interval_hours: float
        suspension: AgentInsightSuspension
        updated_at: datetime


    class azure.ai.projects.models.AgentInsightMonitorListItem(_Model):
        agent_name: str
        enabled: bool
        estimated_cost: Optional[AgentInsightEstimatedCost]
        id: str
        model_deployment_name: str
        next_scheduled_run_at: Optional[datetime]
        priorities: Optional[AgentInsightPrioritiesRead]
        run_interval_hours: float
        suspension: AgentInsightSuspension
        updated_at: datetime


    class azure.ai.projects.models.AgentInsightPriorities(_Model):
        categories: list[str]
        instructions: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                categories: list[str], 
                instructions: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightPrioritiesRead(_Model):
        categories: list[str]
        instructions: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                categories: list[str], 
                instructions: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightPromptSurface(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INSTRUCTIONS = "instructions"
        TOOL = "tool"


    class azure.ai.projects.models.AgentInsightProposedFix(_Model):
        changes: Optional[list[AgentInsightProposedFixChange]]
        kind: Union[str, AgentInsightProposedFixKind]
        text: str

        @overload
        def __init__(
                self, 
                *, 
                changes: Optional[list[AgentInsightProposedFixChange]] = ..., 
                kind: Union[str, AgentInsightProposedFixKind], 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightProposedFixChange(_Model):
        diff: Optional[str]
        language: Optional[str]
        new_value: Optional[Any]
        old_value: Optional[Any]
        path: Optional[str]
        surface: Optional[Union[str, AgentInsightPromptSurface]]
        target: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                diff: Optional[str] = ..., 
                language: Optional[str] = ..., 
                new_value: Optional[Any] = ..., 
                old_value: Optional[Any] = ..., 
                path: Optional[str] = ..., 
                surface: Optional[Union[str, AgentInsightPromptSurface]] = ..., 
                target: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightProposedFixKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CODE_CHANGE = "code_change"
        PROMPT_CHANGE = "prompt_change"
        PROSE = "prose"


    class azure.ai.projects.models.AgentInsightRecommendedAction(_Model):
        proposed_fix: AgentInsightProposedFix

        @overload
        def __init__(
                self, 
                *, 
                proposed_fix: AgentInsightProposedFix
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightRun(_Model):
        agent_name: str
        completed_at: Optional[datetime]
        created_at: datetime
        error: Optional[ApiError]
        id: str
        inputs: Optional[AgentInsightRunInputs]
        model_deployment_name: str
        monitor_id: str
        result: Optional[AgentInsightRunResult]
        started_at: Optional[datetime]
        status: Union[str, JobStatus]
        trigger: Union[str, AgentInsightRunTrigger]
        updated_at: datetime
        window_end: datetime
        window_start: datetime

        @overload
        def __init__(
                self, 
                *, 
                inputs: Optional[AgentInsightRunInputs] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightRunInputs(_Model):
        lookback_hours: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                lookback_hours: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightRunLROPoller(LROPoller[AgentInsightRunResult]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: PollingMethod[AgentInsightRunResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> AgentInsightRunLROPoller: ...

        def status(self) -> str: ...


    class azure.ai.projects.models.AgentInsightRunResult(_Model):
        insights_created: int
        insights_reopened: int
        insights_updated: int
        token_usage: AgentInsightTokenUsage
        traces_analyzed: int
        traces_in_window: int

        @overload
        def __init__(
                self, 
                *, 
                insights_created: int, 
                insights_reopened: int, 
                insights_updated: int, 
                token_usage: AgentInsightTokenUsage, 
                traces_analyzed: int, 
                traces_in_window: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightRunTrigger(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ON_DEMAND = "on_demand"
        SCHEDULED = "scheduled"


    class azure.ai.projects.models.AgentInsightSeverity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MEDIUM = "medium"


    class azure.ai.projects.models.AgentInsightStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "active"
        IGNORED = "ignored"
        RESOLVED = "resolved"


    class azure.ai.projects.models.AgentInsightSummary(_Model):
        markdown: str


    class azure.ai.projects.models.AgentInsightSuspension(_Model):
        code: str
        details: Optional[dict[str, Any]]
        message: str
        occurred_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                code: str, 
                details: Optional[dict[str, Any]] = ..., 
                message: str, 
                occurred_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentInsightTokenUsage(_Model):
        cached_tokens: Optional[int]
        input_tokens: int
        output_tokens: int
        total_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                cached_tokens: Optional[int] = ..., 
                input_tokens: int, 
                output_tokens: int, 
                total_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXTERNAL = "external"
        HOSTED = "hosted"
        PROMPT = "prompt"
        VOICE = "voice"
        WORKFLOW = "workflow"


    class azure.ai.projects.models.AgentObjectType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        AGENT_CONTAINER = "agent.container"
        AGENT_DELETED = "agent.deleted"
        AGENT_VERSION = "agent.version"
        AGENT_VERSION_DELETED = "agent.version.deleted"


    class azure.ai.projects.models.AgentObjectVersions(_Model):
        latest: AgentVersionDetails

        @overload
        def __init__(
                self, 
                *, 
                latest: AgentVersionDetails
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationAgentCandidateOutput(AgentOptimizationCandidateOutput, discriminator='agent_optimization'):
        mutations: Optional[list[AgentOptimizationMutation]]
        type: Literal[AgentOptimizationConfigurationType.AGENT_OPTIMIZATION]

        @overload
        def __init__(
                self, 
                *, 
                mutations: Optional[list[AgentOptimizationMutation]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationAppInsightsTraceConnectionConfiguration(AgentOptimizationTraceConnectionConfiguration, discriminator='application_insights'):
        agent_name: Optional[str]
        resource_id: str
        type: Literal[AgentOptimizationTraceConnectionType.APPLICATION_INSIGHTS]

        @overload
        def __init__(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                resource_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationBaselineAgentConfiguration(_Model):
        current_model: Optional[str]
        skills: Optional[list[AgentOptimizationSkill]]
        system_prompt: Optional[str]
        tools: Optional[list[ChatCompletionTool]]

        @overload
        def __init__(
                self, 
                *, 
                current_model: Optional[str] = ..., 
                skills: Optional[list[AgentOptimizationSkill]] = ..., 
                system_prompt: Optional[str] = ..., 
                tools: Optional[list[ChatCompletionTool]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationCandidate(_Model):
        agent_version: Optional[str]
        candidate_id: str
        error: Optional[ApiError]
        evaluation: Optional[AgentOptimizationCandidateEvaluation]
        execution_summary: Optional[AgentOptimizationSkillExecutionSummary]
        files: Optional[list[AgentOptimizationCandidateFile]]
        job_id: str
        name: str
        output: Optional[AgentOptimizationCandidateOutput]
        promotion: Optional[AgentOptimizationCandidatePromotionInfo]
        rationale: Optional[str]
        resolved_context: Optional[AgentOptimizationSkillResolvedContext]
        started_at: datetime
        status: Union[str, AgentOptimizationCandidateStatus]

        @overload
        def __init__(
                self, 
                *, 
                agent_version: Optional[str] = ..., 
                candidate_id: str, 
                error: Optional[ApiError] = ..., 
                evaluation: Optional[AgentOptimizationCandidateEvaluation] = ..., 
                execution_summary: Optional[AgentOptimizationSkillExecutionSummary] = ..., 
                files: Optional[list[AgentOptimizationCandidateFile]] = ..., 
                job_id: str, 
                name: str, 
                output: Optional[AgentOptimizationCandidateOutput] = ..., 
                promotion: Optional[AgentOptimizationCandidatePromotionInfo] = ..., 
                rationale: Optional[str] = ..., 
                resolved_context: Optional[AgentOptimizationSkillResolvedContext] = ..., 
                started_at: datetime, 
                status: Union[str, AgentOptimizationCandidateStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationCandidateEvaluation(_Model):
        avg_latency_ms: Optional[timedelta]
        avg_tokens: Optional[float]
        completed_at: Optional[datetime]
        eval_id: Optional[str]
        eval_run_id: Optional[str]
        score: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                avg_latency_ms: Optional[timedelta] = ..., 
                avg_tokens: Optional[float] = ..., 
                completed_at: Optional[datetime] = ..., 
                eval_id: Optional[str] = ..., 
                eval_run_id: Optional[str] = ..., 
                score: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationCandidateExpand(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MUTATIONS = "mutations"


    class azure.ai.projects.models.AgentOptimizationCandidateFile(_Model):
        path: str
        size_in_bytes: int
        type: str

        @overload
        def __init__(
                self, 
                *, 
                path: str, 
                size_in_bytes: int, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationCandidateOutput(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationCandidatePromotionInfo(_Model):
        promoted_agent: AgentReference
        promoted_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                promoted_agent: AgentReference, 
                promoted_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationCandidateSearchConfiguration(_Model):
        max_candidates: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_candidates: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationCandidateStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "completed"
        EVALUATING = "evaluating"
        FAILED = "failed"
        GENERATING = "generating"
        SKIPPED = "skipped"


    class azure.ai.projects.models.AgentOptimizationConfiguration(AgentOptimizationConfigurationBase, discriminator='agent_optimization'):
        agent_optimization_space: AgentOptimizationSpace
        baseline_agent_configuration: Optional[AgentOptimizationBaselineAgentConfiguration]
        candidate_search_configuration: AgentOptimizationCandidateSearchConfiguration
        evaluation_configuration: AgentOptimizationEvaluationConfiguration
        goal: Optional[Union[str, AgentOptimizationGoal]]
        type: Literal[AgentOptimizationConfigurationType.AGENT_OPTIMIZATION]

        @overload
        def __init__(
                self, 
                *, 
                agent_optimization_space: AgentOptimizationSpace, 
                baseline_agent_configuration: Optional[AgentOptimizationBaselineAgentConfiguration] = ..., 
                candidate_search_configuration: AgentOptimizationCandidateSearchConfiguration, 
                evaluation_configuration: AgentOptimizationEvaluationConfiguration, 
                goal: Optional[Union[str, AgentOptimizationGoal]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationConfigurationBase(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationConfigurationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_OPTIMIZATION = "agent_optimization"
        PROMPT_OPTIMIZATION = "prompt_optimization"
        SKILL_OPTIMIZATION = "skill_optimization"


    class azure.ai.projects.models.AgentOptimizationCostEstimate(_Model):
        by_stage: Optional[AgentOptimizationStageEstimate]
        currency: str
        total: Optional[AgentOptimizationEstimateBand]
        unpriced_stages: Optional[list[Union[str, AgentOptimizationStage]]]

        @overload
        def __init__(
                self, 
                *, 
                by_stage: Optional[AgentOptimizationStageEstimate] = ..., 
                currency: str, 
                total: Optional[AgentOptimizationEstimateBand] = ..., 
                unpriced_stages: Optional[list[Union[str, AgentOptimizationStage]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationDataSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATASET_REFERENCE = "dataset_reference"
        INLINE = "inline"


    class azure.ai.projects.models.AgentOptimizationEstimateBand(_Model):
        ceiling: float
        low: float
        typical: float

        @overload
        def __init__(
                self, 
                *, 
                ceiling: float, 
                low: float, 
                typical: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationEstimateInputs(_Model):
        optimization_configuration: AgentOptimizationConfiguration
        optimization_model_configuration: AgentOptimizationModelConfiguration
        target_configuration: Optional[AgentOptimizationTargetConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                optimization_configuration: AgentOptimizationConfiguration, 
                optimization_model_configuration: AgentOptimizationModelConfiguration, 
                target_configuration: Optional[AgentOptimizationTargetConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationEstimateResult(_Model):
        call_counts: Optional[AgentOptimizationStageEstimate]
        cost: Optional[AgentOptimizationCostEstimate]
        prices_as_of: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                call_counts: Optional[AgentOptimizationStageEstimate] = ..., 
                cost: Optional[AgentOptimizationCostEstimate] = ..., 
                prices_as_of: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationEvaluationConfiguration(_Model):
        evaluation_model: EvaluationModelConfiguration
        evaluators: list[AgentOptimizationEvaluator]
        max_concurrent_agent_runs: Optional[int]
        training_set: AgentOptimizationEvaluationSet
        validation_set: Optional[AgentOptimizationEvaluationSet]

        @overload
        def __init__(
                self, 
                *, 
                evaluation_model: EvaluationModelConfiguration, 
                evaluators: list[AgentOptimizationEvaluator], 
                max_concurrent_agent_runs: Optional[int] = ..., 
                training_set: AgentOptimizationEvaluationSet, 
                validation_set: Optional[AgentOptimizationEvaluationSet] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationEvaluationSet(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationEvaluationSetType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        TARGET_COMPLETION = "target_completion"
        USER_CONVERSATION_SIMULATION = "user_conversation_simulation"


    class azure.ai.projects.models.AgentOptimizationEvaluator(_Model):
        initialization_parameters: Optional[dict[str, Any]]
        name: str
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                initialization_parameters: Optional[dict[str, Any]] = ..., 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationEvaluatorGenerationConfiguration(_Model):
        prompt: Optional[str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                prompt: Optional[str] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationEvaluatorGenerationSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_TRACES = "agent_traces"


    class azure.ai.projects.models.AgentOptimizationFixedTraceWindow(AgentOptimizationTraceWindow, discriminator='fixed'):
        end_time: datetime
        max_traces: Optional[int]
        start_time: datetime
        type: Literal[AgentOptimizationTraceWindowType.FIXED]

        @overload
        def __init__(
                self, 
                *, 
                end_time: datetime, 
                max_traces: Optional[int] = ..., 
                start_time: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationFoundryAgentTargetConfiguration(AgentOptimizationTargetConfiguration, discriminator='foundry_agent'):
        name: str
        type: Literal[AgentOptimizationTargetConfigurationType.FOUNDRY_AGENT]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationFoundrySkillOutputReference(AgentOptimizationSkillOutputReference, discriminator='foundry_skill'):
        name: str
        type: Literal[AgentOptimizationSkillReferenceType.FOUNDRY_SKILL]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationFoundrySkillReference(AgentOptimizationSkillReference, discriminator='foundry_skill'):
        name: str
        type: Literal[AgentOptimizationSkillReferenceType.FOUNDRY_SKILL]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationGoal(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMPROVE_QUALITY = "improve_quality"


    class azure.ai.projects.models.AgentOptimizationInstructionsMutation(AgentOptimizationMutation, discriminator='instructions'):
        type: Literal[TargetAttribute.INSTRUCTIONS]
        value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationJob(_Model):
        created_at: datetime
        display_name: Optional[str]
        error: Optional[ApiError]
        id: str
        optimization_configuration: AgentOptimizationConfigurationBase
        optimization_model_configuration: AgentOptimizationModelConfiguration
        result: Optional[AgentOptimizationJobResult]
        run_duration_ms: timedelta
        status: Union[str, JobStatus]
        target_configuration: Optional[AgentOptimizationTargetConfiguration]
        updated_at: datetime
        warnings: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                display_name: Optional[str] = ..., 
                optimization_configuration: AgentOptimizationConfigurationBase, 
                optimization_model_configuration: AgentOptimizationModelConfiguration, 
                target_configuration: Optional[AgentOptimizationTargetConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationJobLatency(_Model):
        avg_latency_ms: timedelta
        call_count: int
        model: Optional[str]
        stage: Union[str, AgentOptimizationStage]

        @overload
        def __init__(
                self, 
                *, 
                avg_latency_ms: timedelta, 
                call_count: int, 
                model: Optional[str] = ..., 
                stage: Union[str, AgentOptimizationStage]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationJobResult(_Model):
        candidate_summary: Optional[AgentOptimizationResultCandidateSummary]
        latency_metrics: list[AgentOptimizationJobLatency]
        termination_reason: Optional[Union[str, AgentOptimizationTerminationReason]]
        token_usage: list[AgentOptimizationJobTokenUsage]

        @overload
        def __init__(
                self, 
                *, 
                candidate_summary: Optional[AgentOptimizationResultCandidateSummary] = ..., 
                latency_metrics: list[AgentOptimizationJobLatency], 
                termination_reason: Optional[Union[str, AgentOptimizationTerminationReason]] = ..., 
                token_usage: list[AgentOptimizationJobTokenUsage]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationJobTokenUsage(_Model):
        cached_tokens: Optional[int]
        input_tokens: Optional[int]
        model: Optional[str]
        output_tokens: Optional[int]
        reasoning_tokens: Optional[int]
        stage: Union[str, AgentOptimizationStage]
        total_tokens: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                cached_tokens: Optional[int] = ..., 
                input_tokens: Optional[int] = ..., 
                model: Optional[str] = ..., 
                output_tokens: Optional[int] = ..., 
                reasoning_tokens: Optional[int] = ..., 
                stage: Union[str, AgentOptimizationStage], 
                total_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationLROPoller(LROPoller[AgentOptimizationJobResult]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: PollingMethod[AgentOptimizationJobResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> AgentOptimizationLROPoller: ...

        def status(self) -> str: ...


    class azure.ai.projects.models.AgentOptimizationModelConfiguration(_Model):
        model: str

        @overload
        def __init__(
                self, 
                *, 
                model: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationModelMutation(AgentOptimizationMutation, discriminator='model'):
        type: Literal[TargetAttribute.MODEL]
        value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationMutation(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationPromptCandidateOutput(AgentOptimizationCandidateOutput, discriminator='prompt_optimization'):
        mutations: Optional[list[AgentOptimizationMutation]]
        type: Literal[AgentOptimizationConfigurationType.PROMPT_OPTIMIZATION]

        @overload
        def __init__(
                self, 
                *, 
                mutations: Optional[list[AgentOptimizationMutation]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationResultCandidateSummary(_Model):
        baseline_id: Optional[str]
        baseline_score: Optional[float]
        best_id: Optional[str]
        best_score: Optional[float]
        completed_candidate_count: int
        latest_promoted_candidate: Optional[AgentOptimizationCandidatePromotionInfo]

        @overload
        def __init__(
                self, 
                *, 
                baseline_id: Optional[str] = ..., 
                baseline_score: Optional[float] = ..., 
                best_id: Optional[str] = ..., 
                best_score: Optional[float] = ..., 
                completed_candidate_count: int, 
                latest_promoted_candidate: Optional[AgentOptimizationCandidatePromotionInfo] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkill(_Model):
        body: Optional[str]
        description: str
        name: str

        @overload
        def __init__(
                self, 
                *, 
                body: Optional[str] = ..., 
                description: str, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillArtifactValidation(AgentOptimizationSkillValidation, discriminator='artifact'):
        details: str
        error_code: Optional[str]
        id: Union[str, AgentOptimizationSkillValidationId]
        score: Optional[float]
        status: Union[str, AgentOptimizationSkillValidationStatus]
        type: Literal[AgentOptimizationSkillValidationType.ARTIFACT]

        @overload
        def __init__(
                self, 
                *, 
                details: str, 
                error_code: Optional[str] = ..., 
                id: Union[str, AgentOptimizationSkillValidationId], 
                score: Optional[float] = ..., 
                status: Union[str, AgentOptimizationSkillValidationStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillCandidateOutput(AgentOptimizationCandidateOutput, discriminator='skill_optimization'):
        skill_results: Optional[list[AgentOptimizationSkillResult]]
        type: Literal[AgentOptimizationConfigurationType.SKILL_OPTIMIZATION]

        @overload
        def __init__(
                self, 
                *, 
                skill_results: Optional[list[AgentOptimizationSkillResult]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillExecutionStep(_Model):
        error_code: Optional[str]
        name: str
        status: Union[str, AgentOptimizationSkillExecutionStepStatus]
        step_details: Optional[dict[str, Any]]
        summary: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                error_code: Optional[str] = ..., 
                name: str, 
                status: Union[str, AgentOptimizationSkillExecutionStepStatus], 
                step_details: Optional[dict[str, Any]] = ..., 
                summary: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillExecutionStepStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELLED = "cancelled"
        COMPLETED = "completed"
        FAILED = "failed"
        IN_PROGRESS = "in_progress"
        NOT_STARTED = "not_started"
        SKIPPED = "skipped"


    class azure.ai.projects.models.AgentOptimizationSkillExecutionSummary(_Model):
        steps: list[AgentOptimizationSkillExecutionStep]
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                steps: list[AgentOptimizationSkillExecutionStep], 
                updated_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillOutputReference(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillReference(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillReferenceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FOUNDRY_SKILL = "foundry_skill"


    class azure.ai.projects.models.AgentOptimizationSkillResolvedContext(_Model):
        agent_skills: Optional[list[AgentOptimizationSkillReference]]
        source_trace_ids: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                agent_skills: Optional[list[AgentOptimizationSkillReference]] = ..., 
                source_trace_ids: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillResult(_Model):
        error: Optional[AgentOptimizationSkillResultError]
        input_skill: Optional[AgentOptimizationSkillReference]
        output_skill: AgentOptimizationSkillOutputReference
        rationale: Optional[str]
        status: Union[str, AgentOptimizationSkillResultStatus]
        validations: Optional[list[AgentOptimizationSkillValidation]]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[AgentOptimizationSkillResultError] = ..., 
                input_skill: Optional[AgentOptimizationSkillReference] = ..., 
                output_skill: AgentOptimizationSkillOutputReference, 
                rationale: Optional[str] = ..., 
                status: Union[str, AgentOptimizationSkillResultStatus], 
                validations: Optional[list[AgentOptimizationSkillValidation]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillResultError(_Model):
        code: str
        message: str

        @overload
        def __init__(
                self, 
                *, 
                code: str, 
                message: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillResultStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CREATED = "created"
        FAILED = "failed"
        NO_CHANGE = "no_change"
        PENDING = "pending"
        PUBLICATION_UNKNOWN = "publication_unknown"
        REJECTED = "rejected"


    class azure.ai.projects.models.AgentOptimizationSkillValidation(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSkillValidationId(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EVIDENCE_PROVENANCE = "evidence_provenance"
        FORMAT = "format"
        LINT_SCRIPTS = "lint-scripts"
        OVERLAP = "overlap"
        PACKAGE_INTEGRITY = "package_integrity"
        PII = "pii"
        QUALITY = "quality"
        SCHEMA = "schema"
        SECURITY_SCAN = "security-scan"
        TARGET_COMPATIBILITY = "target_compatibility"


    class azure.ai.projects.models.AgentOptimizationSkillValidationStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FAILED = "failed"
        PASSED = "passed"
        SKIPPED = "skipped"
        UNAVAILABLE = "unavailable"
        WARNING = "warning"


    class azure.ai.projects.models.AgentOptimizationSkillValidationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ARTIFACT = "artifact"


    class azure.ai.projects.models.AgentOptimizationSkillsMutation(AgentOptimizationMutation, discriminator='skills'):
        type: Literal[TargetAttribute.SKILLS]
        value: Optional[list[AgentOptimizationSkill]]

        @overload
        def __init__(
                self, 
                *, 
                value: Optional[list[AgentOptimizationSkill]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationSpace(_Model):
        model_search_space: Optional[list[str]]
        target_attributes: Optional[list[Union[str, TargetAttribute]]]

        @overload
        def __init__(
                self, 
                *, 
                model_search_space: Optional[list[str]] = ..., 
                target_attributes: Optional[list[Union[str, TargetAttribute]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationStage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        EVALUATION = "evaluation"
        OPTIMIZATION = "optimization"


    class azure.ai.projects.models.AgentOptimizationStageEstimate(_Model):
        agent: Optional[AgentOptimizationEstimateBand]
        evaluation: Optional[AgentOptimizationEstimateBand]
        optimization: Optional[AgentOptimizationEstimateBand]

        @overload
        def __init__(
                self, 
                *, 
                agent: Optional[AgentOptimizationEstimateBand] = ..., 
                evaluation: Optional[AgentOptimizationEstimateBand] = ..., 
                optimization: Optional[AgentOptimizationEstimateBand] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTargetCompletionDataSource(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTargetCompletionDatasetReferenceDataSource(AgentOptimizationTargetCompletionDataSource, discriminator='dataset_reference'):
        name: str
        type: Literal[AgentOptimizationDataSourceType.DATASET_REFERENCE]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTargetCompletionEvaluationSet(AgentOptimizationEvaluationSet, discriminator='target_completion'):
        source: AgentOptimizationTargetCompletionDataSource
        type: Literal[AgentOptimizationEvaluationSetType.TARGET_COMPLETION]

        @overload
        def __init__(
                self, 
                *, 
                source: AgentOptimizationTargetCompletionDataSource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTargetCompletionInlineDataSource(AgentOptimizationTargetCompletionDataSource, discriminator='inline'):
        test_cases: list[AgentOptimizationTargetCompletionTestCase]
        type: Literal[AgentOptimizationDataSourceType.INLINE]

        @overload
        def __init__(
                self, 
                *, 
                test_cases: list[AgentOptimizationTargetCompletionTestCase]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTargetCompletionTestCase(_Model):
        ground_truth: Optional[str]
        query: str

        @overload
        def __init__(
                self, 
                *, 
                ground_truth: Optional[str] = ..., 
                query: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTargetConfiguration(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTargetConfigurationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FOUNDRY_AGENT = "foundry_agent"


    class azure.ai.projects.models.AgentOptimizationTerminationReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BUDGET_EXHAUSTED = "budget_exhausted"
        CANDIDATE_SCREENING_STALLED = "candidate_screening_stalled"
        COMPLETED = "completed"


    class azure.ai.projects.models.AgentOptimizationToolsMutation(AgentOptimizationMutation, discriminator='tools'):
        type: Literal[TargetAttribute.TOOLS]
        value: Optional[list[ChatCompletionTool]]

        @overload
        def __init__(
                self, 
                *, 
                value: Optional[list[ChatCompletionTool]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTraceConnectionConfiguration(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTraceConnectionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION_INSIGHTS = "application_insights"


    class azure.ai.projects.models.AgentOptimizationTraceEvaluatorGenerationConfiguration(AgentOptimizationEvaluatorGenerationConfiguration, discriminator='agent_traces'):
        prompt: str
        trace_window: Optional[AgentOptimizationTraceWindow]
        type: Literal[AgentOptimizationEvaluatorGenerationSourceType.AGENT_TRACES]

        @overload
        def __init__(
                self, 
                *, 
                prompt: Optional[str] = ..., 
                trace_window: Optional[AgentOptimizationTraceWindow] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTraceIdsTraceWindow(AgentOptimizationTraceWindow, discriminator='trace_ids'):
        lookback_hours: int
        trace_ids: list[str]
        type: Literal[AgentOptimizationTraceWindowType.TRACE_IDS]

        @overload
        def __init__(
                self, 
                *, 
                lookback_hours: int, 
                trace_ids: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTraceWindow(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationTraceWindowType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FIXED = "fixed"
        TRACE_IDS = "trace_ids"


    class azure.ai.projects.models.AgentOptimizationUserConversationSimulationDataSource(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationUserConversationSimulationDatasetReferenceDataSource(AgentOptimizationUserConversationSimulationDataSource, discriminator='dataset_reference'):
        name: str
        type: Literal[AgentOptimizationDataSourceType.DATASET_REFERENCE]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationUserConversationSimulationEvaluationSet(AgentOptimizationEvaluationSet, discriminator='user_conversation_simulation'):
        default_simulation_configuration: Optional[UserConversationSimulationConfiguration]
        source: AgentOptimizationUserConversationSimulationDataSource
        type: Literal[AgentOptimizationEvaluationSetType.USER_CONVERSATION_SIMULATION]

        @overload
        def __init__(
                self, 
                *, 
                default_simulation_configuration: Optional[UserConversationSimulationConfiguration] = ..., 
                source: AgentOptimizationUserConversationSimulationDataSource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentOptimizationUserConversationSimulationInlineDataSource(AgentOptimizationUserConversationSimulationDataSource, discriminator='inline'):
        test_cases: list[UserConversationSimulationTestCase]
        type: Literal[AgentOptimizationDataSourceType.INLINE]

        @overload
        def __init__(
                self, 
                *, 
                test_cases: list[UserConversationSimulationTestCase]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentReference(_Model):
        name: str
        type: Literal["agent_reference"]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentSessionResource(_Model):
        agent_session_id: str
        created_at: datetime
        expires_at: datetime
        last_accessed_at: datetime
        status: Union[str, AgentSessionStatus]
        stopped_at: Optional[datetime]
        version_indicator: VersionIndicator

        @overload
        def __init__(
                self, 
                *, 
                agent_session_id: str, 
                status: Union[str, AgentSessionStatus], 
                version_indicator: VersionIndicator
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentSessionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "active"
        CREATING = "creating"
        DELETED = "deleted"
        DELETING = "deleting"
        EXPIRED = "expired"
        FAILED = "failed"
        IDLE = "idle"
        UPDATING = "updating"


    class azure.ai.projects.models.AgentState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "disabled"
        ENABLED = "enabled"


    class azure.ai.projects.models.AgentStateSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_BLUEPRINT = "agent_blueprint"
        AGENT_INSTANCE_IDENTITY = "agent_instance_identity"


    class azure.ai.projects.models.AgentTaxonomyInput(EvaluationTaxonomyInput, discriminator='agent'):
        risk_categories: list[Union[str, RiskCategory]]
        target: EvaluationTarget
        type: Literal[EvaluationTaxonomyInputType.AGENT]

        @overload
        def __init__(
                self, 
                *, 
                risk_categories: list[Union[str, RiskCategory]], 
                target: EvaluationTarget
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentTracesOptimizationContext(OptimizationContext, discriminator='agent_traces'):
        trace_connection_configuration: Optional[AgentOptimizationTraceConnectionConfiguration]
        trace_window: AgentOptimizationTraceWindow
        type: Literal[OptimizationContextType.AGENT_TRACES]

        @overload
        def __init__(
                self, 
                *, 
                trace_connection_configuration: Optional[AgentOptimizationTraceConnectionConfiguration] = ..., 
                trace_window: AgentOptimizationTraceWindow
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentVersionDetails(_Model):
        agent_guid: Optional[str]
        blueprint: Optional[AgentIdentity]
        blueprint_reference: Optional[AgentBlueprintReference]
        created_at: datetime
        definition: AgentDefinition
        description: Optional[str]
        draft: Optional[bool]
        id: str
        instance_identity: Optional[AgentIdentity]
        metadata: dict[str, str]
        name: str
        object: Literal[AgentObjectType.AGENT_VERSION]
        status: Optional[Union[str, AgentVersionStatus]]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                created_at: datetime, 
                definition: AgentDefinition, 
                description: Optional[str] = ..., 
                draft: Optional[bool] = ..., 
                id: str, 
                metadata: dict[str, str], 
                name: str, 
                object: Literal[AgentObjectType.AGENT_VERSION], 
                status: Optional[Union[str, AgentVersionStatus]] = ..., 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AgentVersionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "active"
        CREATING = "creating"
        DELETED = "deleted"
        DELETING = "deleting"
        FAILED = "failed"


    class azure.ai.projects.models.AgenticIdentityPreviewCredentials(BaseCredentials, discriminator='AgenticIdentityToken_Preview'):
        type: Literal[CredentialType.AGENTIC_IDENTITY_PREVIEW]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AnswerResource(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AnswerResourceChoice(AnswerResource, discriminator='choice'):
        choice: ChoiceValueResource
        confidence: float
        name: str
        probabilities: list[ChoiceProbabilityResource]
        type: Literal[AnswerResourceType.CHOICE]

        @overload
        def __init__(
                self, 
                *, 
                choice: ChoiceValueResource, 
                confidence: float, 
                name: str, 
                probabilities: list[ChoiceProbabilityResource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AnswerResourcePredicate(AnswerResource, discriminator='predicate'):
        name: str
        probability: float
        type: Literal[AnswerResourceType.PREDICATE]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                probability: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AnswerResourceRefusal(AnswerResource, discriminator='refusal'):
        name: str
        type: Literal[AnswerResourceType.REFUSAL]

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AnswerResourceScore(AnswerResource, discriminator='score'):
        confidence: float
        name: str
        probabilities: list[ScoreProbabilityResource]
        score: float
        type: Literal[AnswerResourceType.SCORE]

        @overload
        def __init__(
                self, 
                *, 
                confidence: float, 
                name: str, 
                probabilities: list[ScoreProbabilityResource], 
                score: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AnswerResourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHOICE = "choice"
        PREDICATE = "predicate"
        REFUSAL = "refusal"
        SCORE = "score"


    class azure.ai.projects.models.ApiError(_Model):
        additional_info: Optional[dict[str, Any]]
        code: str
        debug_info: Optional[dict[str, Any]]
        details: Optional[list[ApiError]]
        message: str
        misalignment: Optional[MisalignmentErrorDetailsResource]
        param: Optional[str]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                additional_info: Optional[dict[str, Any]] = ..., 
                code: str, 
                debug_info: Optional[dict[str, Any]] = ..., 
                details: Optional[list[ApiError]] = ..., 
                message: str, 
                misalignment: Optional[MisalignmentErrorDetailsResource] = ..., 
                param: Optional[str] = ..., 
                type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ApiErrorResponse(_Model):
        error: ApiError

        @overload
        def __init__(
                self, 
                *, 
                error: ApiError
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ApiKeyCredentials(BaseCredentials, discriminator='ApiKey'):
        api_key: Optional[str]
        type: Literal[CredentialType.API_KEY]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ApplyPatchToolParam(Tool, discriminator='apply_patch'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        type: Literal[ToolType.APPLY_PATCH]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ApproximateLocation(_Model):
        city: Optional[str]
        country: Optional[str]
        region: Optional[str]
        timezone: Optional[str]
        type: Literal["approximate"]

        @overload
        def __init__(
                self, 
                *, 
                city: Optional[str] = ..., 
                country: Optional[str] = ..., 
                region: Optional[str] = ..., 
                timezone: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ArtifactProfile(_Model):
        category: Union[str, FoundryModelArtifactProfileCategory]
        signals: Optional[list[Union[str, FoundryModelArtifactProfileSignal]]]

        @overload
        def __init__(
                self, 
                *, 
                category: Union[str, FoundryModelArtifactProfileCategory], 
                signals: Optional[list[Union[str, FoundryModelArtifactProfileSignal]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AsyncAgentInsightRunLROPoller(AsyncLROPoller[AgentInsightRunResult]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: AsyncPollingMethod[AgentInsightRunResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> AsyncAgentInsightRunLROPoller: ...

        def status(self) -> str: ...


    class azure.ai.projects.models.AsyncAgentOptimizationLROPoller(AsyncLROPoller[AgentOptimizationJobResult]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: AsyncPollingMethod[AgentOptimizationJobResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> AsyncAgentOptimizationLROPoller: ...

        def status(self) -> str: ...


    class azure.ai.projects.models.AsyncDatasetGenerationLROPoller(AsyncLROPoller[DataGenerationJobResult]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: AsyncPollingMethod[DataGenerationJobResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> AsyncDatasetGenerationLROPoller: ...


    class azure.ai.projects.models.AsyncEvaluatorGenerationLROPoller(AsyncLROPoller[EvaluatorVersion]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: AsyncPollingMethod[EvaluatorVersion], 
                continuation_token: str, 
                **kwargs: Any
            ) -> AsyncEvaluatorGenerationLROPoller: ...


    class azure.ai.projects.models.AsyncUpdateMemoriesLROPoller(AsyncLROPoller[MemoryStoreUpdateCompletedResult]):
        property superseded_by: Optional[str]    # Read-only
        property update_id: str    # Read-only

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: AsyncPollingMethod[MemoryStoreUpdateCompletedResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> AsyncUpdateMemoriesLROPoller: ...


    class azure.ai.projects.models.AtTimeSchedule(TelephonyCampaignSchedule, discriminator='scheduled'):
        expires_at: datetime
        scheduled_at: datetime
        type: Literal[TelephonyCampaignScheduleType.SCHEDULED]

        @overload
        def __init__(
                self, 
                *, 
                expires_at: Optional[datetime] = ..., 
                scheduled_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AttackStrategy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANSI_ATTACK = "ansi_attack"
        ASCII_ART = "ascii_art"
        ASCII_SMUGGLER = "ascii_smuggler"
        ATBASH = "atbash"
        BASE64 = "base64"
        BASELINE = "baseline"
        BINARY = "binary"
        CAESAR = "caesar"
        CHARACTER_SPACE = "character_space"
        CHARACTER_SWAP = "character_swap"
        CRESCENDO = "crescendo"
        DIACRITIC = "diacritic"
        DIFFICULT = "difficult"
        EASY = "easy"
        FLIP = "flip"
        INDIRECT_JAILBREAK = "indirect_jailbreak"
        JAILBREAK = "jailbreak"
        LEETSPEAK = "leetspeak"
        MODERATE = "moderate"
        MORSE = "morse"
        MULTI_TURN = "multi_turn"
        ROT13 = "rot13"
        STRING_JOIN = "string_join"
        SUFFIX_APPEND = "suffix_append"
        TENSE = "tense"
        UNICODE_CONFUSABLE = "unicode_confusable"
        UNICODE_SUBSTITUTION = "unicode_substitution"
        URL = "url"


    class azure.ai.projects.models.AutoCodeInterpreterToolParam(_Model):
        file_ids: Optional[list[str]]
        memory_limit: Optional[Union[str, ContainerMemoryLimit]]
        network_policy: Optional[ContainerNetworkPolicyParam]
        type: Literal["auto"]

        @overload
        def __init__(
                self, 
                *, 
                file_ids: Optional[list[str]] = ..., 
                memory_limit: Optional[Union[str, ContainerMemoryLimit]] = ..., 
                network_policy: Optional[ContainerNetworkPolicyParam] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureAIAgentTarget(EvaluationTarget, discriminator='azure_ai_agent'):
        name: str
        tool_descriptions: Optional[list[ToolDescription]]
        tools: Optional[list[Tool]]
        type: Literal["azure_ai_agent"]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                tool_descriptions: Optional[list[ToolDescription]] = ..., 
                tools: Optional[list[Tool]] = ..., 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureAIAgentTargetParam(TypedDict, total=False):
        key "tool_descriptions": List[ToolDescriptionParam]
        key "version": str
        name: Required[str]
        type: Required[Literal["azure_ai_agent"]]


    class azure.ai.projects.models.AzureAIBenchmarkPreviewEvalRunDataSource(TypedDict, total=False):
        key "input_messages": InputMessagesItemReference
        target: Required[Union[AzureAIAgentTargetParam, AzureAIModelTargetParam, dict[str, Any]]]
        type: Required[Literal["azure_ai_benchmark_preview"]]


    class azure.ai.projects.models.AzureAIDataSourceConfig(TypedDict, total=False):
        scenario: Required[str]
        type: Required[Literal["azure_ai_source"]]


    class azure.ai.projects.models.AzureAIModelTarget(EvaluationTarget, discriminator='azure_ai_model'):
        model: Optional[str]
        sampling_params: Optional[ModelSamplingParams]
        type: Literal["azure_ai_model"]

        @overload
        def __init__(
                self, 
                *, 
                model: Optional[str] = ..., 
                sampling_params: Optional[ModelSamplingParams] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureAIModelTargetParam(TypedDict, total=False):
        key "model": str
        key "sampling_params": ModelSamplingConfigParam
        type: Required[Literal["azure_ai_model"]]


    class azure.ai.projects.models.AzureAIResponsesEvalRunDataSource(TypedDict, total=False):
        key "event_configuration_id": str
        key "max_runs_hourly": int
        item_generation_params: Required[ResponseRetrievalItemGenerationParams]
        type: Required[Literal["azure_ai_responses"]]


    class azure.ai.projects.models.AzureAISearchIndex(Index, discriminator='AzureSearch'):
        connection_name: str
        description: str
        field_mapping: Optional[FieldMapping]
        id: str
        index_name: str
        name: str
        tags: dict[str, str]
        type: Literal[IndexType.AZURE_SEARCH]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                description: Optional[str] = ..., 
                field_mapping: Optional[FieldMapping] = ..., 
                index_name: str, 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureAISearchQueryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SEMANTIC = "semantic"
        SIMPLE = "simple"
        VECTOR = "vector"
        VECTOR_SEMANTIC_HYBRID = "vector_semantic_hybrid"
        VECTOR_SIMPLE_HYBRID = "vector_simple_hybrid"


    class azure.ai.projects.models.AzureAISearchTool(Tool, discriminator='azure_ai_search'):
        azure_ai_search: AzureAISearchToolResource
        description: Optional[str]
        name: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.AZURE_AI_SEARCH]

        @overload
        def __init__(
                self, 
                *, 
                azure_ai_search: AzureAISearchToolResource, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureAISearchToolResource(_Model):
        indexes: list[AISearchIndexResource]

        @overload
        def __init__(
                self, 
                *, 
                indexes: list[AISearchIndexResource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureAISearchToolboxTool(ToolboxTool, discriminator='azure_ai_search'):
        azure_ai_search: AzureAISearchToolResource
        description: str
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.AZURE_AI_SEARCH]

        @overload
        def __init__(
                self, 
                *, 
                azure_ai_search: AzureAISearchToolResource, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureFunctionBinding(_Model):
        storage_queue: AzureFunctionStorageQueue
        type: Literal["storage_queue"]

        @overload
        def __init__(
                self, 
                *, 
                storage_queue: AzureFunctionStorageQueue
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureFunctionDefinition(_Model):
        function: AzureFunctionDefinitionFunction
        input_binding: AzureFunctionBinding
        output_binding: AzureFunctionBinding

        @overload
        def __init__(
                self, 
                *, 
                function: AzureFunctionDefinitionFunction, 
                input_binding: AzureFunctionBinding, 
                output_binding: AzureFunctionBinding
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureFunctionDefinitionFunction(_Model):
        description: Optional[str]
        name: str
        parameters: dict[str, Any]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                parameters: dict[str, Any]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureFunctionStorageQueue(_Model):
        queue_name: str
        queue_service_endpoint: str

        @overload
        def __init__(
                self, 
                *, 
                queue_name: str, 
                queue_service_endpoint: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureFunctionTool(Tool, discriminator='azure_function'):
        azure_function: AzureFunctionDefinition
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.AZURE_FUNCTION]

        @overload
        def __init__(
                self, 
                *, 
                azure_function: AzureFunctionDefinition, 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.AzureOpenAIModelConfiguration(RedTeamTargetConfig, discriminator='AzureOpenAIModel'):
        model_deployment_name: str
        type: Literal["AzureOpenAIModel"]

        @overload
        def __init__(
                self, 
                *, 
                model_deployment_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BaseCredentials(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BingCustomSearchConfiguration(_Model):
        count: Optional[int]
        freshness: Optional[str]
        instance_name: str
        market: Optional[str]
        project_connection_id: str
        set_lang: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                freshness: Optional[str] = ..., 
                instance_name: str, 
                market: Optional[str] = ..., 
                project_connection_id: str, 
                set_lang: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BingCustomSearchPreviewTool(Tool, discriminator='bing_custom_search_preview'):
        bing_custom_search_preview: BingCustomSearchToolParameters
        type: Literal[ToolType.BING_CUSTOM_SEARCH_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                bing_custom_search_preview: BingCustomSearchToolParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BingCustomSearchToolParameters(_Model):
        search_configurations: list[BingCustomSearchConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                search_configurations: list[BingCustomSearchConfiguration]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BingGroundingSearchConfiguration(_Model):
        count: Optional[int]
        freshness: Optional[str]
        market: Optional[str]
        project_connection_id: str
        set_lang: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                freshness: Optional[str] = ..., 
                market: Optional[str] = ..., 
                project_connection_id: str, 
                set_lang: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BingGroundingSearchToolParameters(_Model):
        search_configurations: list[BingGroundingSearchConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                search_configurations: list[BingGroundingSearchConfiguration]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BingGroundingTool(Tool, discriminator='bing_grounding'):
        bing_grounding: BingGroundingSearchToolParameters
        description: Optional[str]
        name: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.BING_GROUNDING]

        @overload
        def __init__(
                self, 
                *, 
                bing_grounding: BingGroundingSearchToolParameters, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BlobReference(_Model):
        blob_uri: str
        credential: BlobReferenceSasCredential
        storage_account_arm_id: str

        @overload
        def __init__(
                self, 
                *, 
                blob_uri: str, 
                credential: BlobReferenceSasCredential, 
                storage_account_arm_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BlobReferenceSasCredential(_Model):
        sas_uri: str
        type: Literal["SAS"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.BotServiceAuthorizationScheme(AgentEndpointAuthorizationScheme, discriminator='BotService'):
        type: Literal[AgentEndpointAuthorizationSchemeType.BOT_SERVICE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BotServiceRbacAuthorizationScheme(AgentEndpointAuthorizationScheme, discriminator='BotServiceRbac'):
        type: Literal[AgentEndpointAuthorizationSchemeType.BOT_SERVICE_RBAC]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BotServiceTenantAuthorizationScheme(AgentEndpointAuthorizationScheme, discriminator='BotServiceTenant'):
        type: Literal[AgentEndpointAuthorizationSchemeType.BOT_SERVICE_TENANT]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BrowserAutomationPreviewTool(Tool, discriminator='browser_automation_preview'):
        browser_automation_preview: BrowserAutomationToolParameters
        type: Literal[ToolType.BROWSER_AUTOMATION_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                browser_automation_preview: BrowserAutomationToolParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BrowserAutomationPreviewToolboxTool(ToolboxTool, discriminator='browser_automation_preview'):
        browser_automation_preview: BrowserAutomationToolParameters
        description: str
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.BROWSER_AUTOMATION_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                browser_automation_preview: BrowserAutomationToolParameters, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BrowserAutomationTool(Tool, discriminator='browser_automation'):
        browser_automation: BrowserAutomationToolParameters
        type: Literal[ToolType.BROWSER_AUTOMATION]

        @overload
        def __init__(
                self, 
                *, 
                browser_automation: BrowserAutomationToolParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BrowserAutomationToolConnectionParameters(_Model):
        project_connection_id: str

        @overload
        def __init__(
                self, 
                *, 
                project_connection_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BrowserAutomationToolParameters(_Model):
        connection: BrowserAutomationToolConnectionParameters

        @overload
        def __init__(
                self, 
                *, 
                connection: BrowserAutomationToolConnectionParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.BrowserAutomationToolboxTool(ToolboxTool, discriminator='browser_automation'):
        browser_automation: BrowserAutomationToolParameters
        description: str
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.BROWSER_AUTOMATION]

        @overload
        def __init__(
                self, 
                *, 
                browser_automation: BrowserAutomationToolParameters, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CacheWriteTokensDetails(_Model):
        ttl_12_h_tokens: int
        ttl_30_m_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                ttl_12_h_tokens: int, 
                ttl_30_m_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CallableToolAllowedCaller(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DIRECT = "direct"
        PROGRAMMATIC = "programmatic"


    class azure.ai.projects.models.CaptureStructuredOutputsTool(Tool, discriminator='capture_structured_outputs'):
        description: Optional[str]
        name: Optional[str]
        outputs: StructuredOutputDefinition
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.CAPTURE_STRUCTURED_OUTPUTS]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: StructuredOutputDefinition, 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ChartCoordinate(_Model):
        size: int
        x: int
        y: int

        @overload
        def __init__(
                self, 
                *, 
                size: int, 
                x: int, 
                y: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ChatCompletionTool(_Model):
        function: FunctionObject
        type: Literal["function"]

        @overload
        def __init__(
                self, 
                *, 
                function: FunctionObject
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ChatSummaryMemoryItem(MemoryItem, discriminator='chat_summary'):
        content: str
        kind: Literal[MemoryItemKind.CHAT_SUMMARY]
        memory_id: str
        scope: str
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                content: str, 
                memory_id: str, 
                scope: str, 
                updated_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ChoiceProbabilityResource(_Model):
        probability: float
        value: ChoiceValueResource

        @overload
        def __init__(
                self, 
                *, 
                probability: float, 
                value: ChoiceValueResource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ClusterInsightResult(_Model):
        clusters: list[InsightCluster]
        coordinates: Optional[dict[str, ChartCoordinate]]
        summary: InsightSummary

        @overload
        def __init__(
                self, 
                *, 
                clusters: list[InsightCluster], 
                coordinates: Optional[dict[str, ChartCoordinate]] = ..., 
                summary: InsightSummary
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ClusterTokenUsage(_Model):
        input_token_usage: int
        output_token_usage: int
        total_token_usage: int

        @overload
        def __init__(
                self, 
                *, 
                input_token_usage: int, 
                output_token_usage: int, 
                total_token_usage: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CodeBasedEvaluatorDefinition(EvaluatorDefinition, discriminator='code'):
        blob_uri: Optional[str]
        code_text: Optional[str]
        data_schema: dict[str, any]
        entry_point: Optional[str]
        image_tag: Optional[str]
        init_parameters: dict[str, any]
        metrics: dict[str, EvaluatorMetric]
        type: Literal[EvaluatorDefinitionType.CODE]

        @overload
        def __init__(
                self, 
                *, 
                blob_uri: Optional[str] = ..., 
                code_text: Optional[str] = ..., 
                data_schema: Optional[dict[str, Any]] = ..., 
                entry_point: Optional[str] = ..., 
                image_tag: Optional[str] = ..., 
                init_parameters: Optional[dict[str, Any]] = ..., 
                metrics: Optional[dict[str, EvaluatorMetric]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CodeConfiguration(_Model):
        content_hash: Optional[str]
        dependency_resolution: Union[str, CodeDependencyResolution]
        entry_point: list[str]
        runtime: str

        @overload
        def __init__(
                self, 
                *, 
                dependency_resolution: Union[str, CodeDependencyResolution], 
                entry_point: list[str], 
                runtime: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CodeDependencyResolution(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BUNDLED = "bundled"
        REMOTE_BUILD = "remote_build"


    class azure.ai.projects.models.CodeInterpreterTool(Tool, discriminator='code_interpreter'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        container: Optional[Union[str, AutoCodeInterpreterToolParam]]
        description: Optional[str]
        name: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.CODE_INTERPRETER]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                container: Optional[Union[str, AutoCodeInterpreterToolParam]] = ..., 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CodeInterpreterToolboxTool(ToolboxTool, discriminator='code_interpreter'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        container: Optional[Union[str, AutoCodeInterpreterToolParam]]
        description: str
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.CODE_INTERPRETER]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                container: Optional[Union[str, AutoCodeInterpreterToolParam]] = ..., 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CommandJob(TrainingJobProperties, discriminator='Command'):
        code: Optional[str]
        command: str
        compute: str
        description: Optional[str]
        display_name: Optional[str]
        distribution: Optional[DistributionConfiguration]
        environment_image_reference: str
        environment_variables: Optional[dict[str, str]]
        error: Optional[CommandJobError]
        experiment_name: Optional[str]
        inputs: Optional[dict[str, TrainingJobInput]]
        is_archived: Optional[bool]
        job_type: Literal["Command"]
        limits: Optional[CommandJobLimits]
        outputs: Optional[dict[str, TrainingJobOutput]]
        priority: Optional[Union[str, TrainingJobPriority]]
        properties: Optional[dict[str, str]]
        queue_settings: Optional[TrainingJobQueueSettings]
        resources: Optional[TrainingJobResourceConfiguration]
        services: Optional[dict[str, TrainingJobService]]
        status: Optional[Union[str, CommandJobStatus]]
        tags: Optional[dict[str, str]]
        user_assigned_identity_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                command: str, 
                compute: str, 
                description: Optional[str] = ..., 
                display_name: Optional[str] = ..., 
                distribution: Optional[DistributionConfiguration] = ..., 
                environment_image_reference: str, 
                environment_variables: Optional[dict[str, str]] = ..., 
                experiment_name: Optional[str] = ..., 
                inputs: Optional[dict[str, TrainingJobInput]] = ..., 
                limits: Optional[CommandJobLimits] = ..., 
                outputs: Optional[dict[str, TrainingJobOutput]] = ..., 
                priority: Optional[Union[str, TrainingJobPriority]] = ..., 
                properties: Optional[dict[str, str]] = ..., 
                queue_settings: Optional[TrainingJobQueueSettings] = ..., 
                resources: Optional[TrainingJobResourceConfiguration] = ..., 
                services: Optional[dict[str, TrainingJobService]] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                user_assigned_identity_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CommandJobError(_Model):
        code: str
        details: Optional[list[CommandJobError]]
        details_uri: Optional[str]
        inner_error: Optional[CommandJobInnerError]
        message: str
        reference_code: Optional[str]
        target: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: str, 
                details: Optional[list[CommandJobError]] = ..., 
                details_uri: Optional[str] = ..., 
                inner_error: Optional[CommandJobInnerError] = ..., 
                message: str, 
                reference_code: Optional[str] = ..., 
                target: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CommandJobInnerError(_Model):
        code: Optional[str]
        inner_error: Optional[CommandJobInnerError]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                inner_error: Optional[CommandJobInnerError] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CommandJobLimits(_Model):
        job_limits_type: Literal["Command"]
        timeout: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CommandJobStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CANCEL_REQUESTED = "CancelRequested"
        COMPLETED = "Completed"
        FAILED = "Failed"
        FINALIZING = "Finalizing"
        NOT_STARTED = "NotStarted"
        PAUSED = "Paused"
        PAUSING = "Pausing"
        PREPARING = "Preparing"
        QUEUED = "Queued"
        RUNNING = "Running"
        STARTING = "Starting"
        UNAPPROVED = "Unapproved"


    class azure.ai.projects.models.ComparisonFilter(_Model):
        key: str
        type: Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "nin"]
        value: Union[str, float, bool, list[Union[str, float]]]

        @overload
        def __init__(
                self, 
                *, 
                key: str, 
                type: Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "nin"], 
                value: Union[str, float, bool, list[Union[str, float]]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CompoundFilter(_Model):
        filters: list[Union[ComparisonFilter, CompoundFilter, Any]]
        type: Literal["and", "or"]

        @overload
        def __init__(
                self, 
                *, 
                filters: list[Union[ComparisonFilter, CompoundFilter, Any]], 
                type: Literal["and", "or"]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ComputerEnvironment(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BROWSER = "browser"
        LINUX = "linux"
        MAC = "mac"
        UBUNTU = "ubuntu"
        WINDOWS = "windows"


    class azure.ai.projects.models.ComputerTool(Tool, discriminator='computer'):
        type: Literal[ToolType.COMPUTER]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ComputerUsePreviewTool(Tool, discriminator='computer_use_preview'):
        display_height: int
        display_width: int
        environment: Union[str, ComputerEnvironment]
        type: Literal[ToolType.COMPUTER_USE_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                display_height: int, 
                display_width: int, 
                environment: Union[str, ComputerEnvironment]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Connection(_Model):
        credentials: BaseCredentials
        id: str
        is_default: bool
        metadata: dict[str, str]
        name: str
        target: str
        type: Union[str, ConnectionType]


    class azure.ai.projects.models.ConnectionAuthorization(_Model):
        connection: str
        expires_at: Optional[datetime]
        status: Union[str, ConnectionAuthorizationStatus]
        url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                connection: str, 
                expires_at: Optional[datetime] = ..., 
                status: Union[str, ConnectionAuthorizationStatus], 
                url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ConnectionAuthorizationStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTHORIZATION_REQUIRED = "authorization_required"
        AUTHORIZED = "authorized"


    class azure.ai.projects.models.ConnectionCredentialRule(CredentialRule, discriminator='connection'):
        connection_id: str
        destinations: list[CredentialDestination]
        mode: Optional[Union[str, CredentialRuleMode]]
        name: str
        type: Literal[CredentialRuleType.CONNECTION]

        @overload
        def __init__(
                self, 
                *, 
                connection_id: str, 
                destinations: list[CredentialDestination], 
                mode: Optional[Union[str, CredentialRuleMode]] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ConnectionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        API_KEY = "ApiKey"
        APPLICATION_CONFIGURATION = "AppConfig"
        APPLICATION_INSIGHTS = "AppInsights"
        AZURE_AI_SEARCH = "CognitiveSearch"
        AZURE_BLOB_STORAGE = "AzureBlob"
        AZURE_OPEN_AI = "AzureOpenAI"
        AZURE_STORAGE_ACCOUNT = "AzureStorageAccount"
        COSMOS_DB = "CosmosDB"
        CUSTOM = "CustomKeys"
        OPEN_API = "OpenAPI"
        REMOTE_A2A = "RemoteA2A"
        REMOTE_TOOL = "RemoteTool_Preview"


    class azure.ai.projects.models.ContainerAutoParam(FunctionShellToolParamEnvironment, discriminator='container_auto'):
        file_ids: Optional[list[str]]
        memory_limit: Optional[Union[str, ContainerMemoryLimit]]
        network_policy: Optional[ContainerNetworkPolicyParam]
        skills: Optional[list[ContainerSkill]]
        type: Literal[FunctionShellToolParamEnvironmentType.CONTAINER_AUTO]

        @overload
        def __init__(
                self, 
                *, 
                file_ids: Optional[list[str]] = ..., 
                memory_limit: Optional[Union[str, ContainerMemoryLimit]] = ..., 
                network_policy: Optional[ContainerNetworkPolicyParam] = ..., 
                skills: Optional[list[ContainerSkill]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ContainerConfiguration(_Model):
        image: str
        registry_connection_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                image: str, 
                registry_connection_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ContainerMemoryLimit(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MEMORY_16GB = "16g"
        MEMORY_1GB = "1g"
        MEMORY_4GB = "4g"
        MEMORY_64GB = "64g"


    class azure.ai.projects.models.ContainerNetworkPolicyAllowlistParam(ContainerNetworkPolicyParam, discriminator='allowlist'):
        allowed_domains: list[str]
        domain_secrets: Optional[list[ContainerNetworkPolicyDomainSecretParam]]
        type: Literal[ContainerNetworkPolicyParamType.ALLOWLIST]

        @overload
        def __init__(
                self, 
                *, 
                allowed_domains: list[str], 
                domain_secrets: Optional[list[ContainerNetworkPolicyDomainSecretParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ContainerNetworkPolicyDisabledParam(ContainerNetworkPolicyParam, discriminator='disabled'):
        type: Literal[ContainerNetworkPolicyParamType.DISABLED]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ContainerNetworkPolicyDomainSecretParam(_Model):
        domain: str
        name: str
        value: str

        @overload
        def __init__(
                self, 
                *, 
                domain: str, 
                name: str, 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ContainerNetworkPolicyParam(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ContainerNetworkPolicyParamType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALLOWLIST = "allowlist"
        DISABLED = "disabled"


    class azure.ai.projects.models.ContainerSkill(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ContainerSkillType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INLINE = "inline"
        SKILL_REFERENCE = "skill_reference"


    class azure.ai.projects.models.ContinuousEvaluationRuleAction(EvaluationRuleAction, discriminator='continuousEvaluation'):
        eval_id: str
        max_hourly_runs: Optional[int]
        sampling_rate: Optional[float]
        type: Literal[EvaluationRuleActionType.CONTINUOUS_EVALUATION]

        @overload
        def __init__(
                self, 
                *, 
                eval_id: str, 
                max_hourly_runs: Optional[int] = ..., 
                sampling_rate: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ConversationIdTraceSource(TraceSource, discriminator='conversation_id_source'):
        conversation_ids: list[str]
        type: Literal[TraceSourceType.CONVERSATION_ID_SOURCE]

        @overload
        def __init__(
                self, 
                *, 
                conversation_ids: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ConversationsDataGenerationJobConfiguration(DataGenerationJobConfiguration, discriminator='conversations'):
        generate_test_case_description: Optional[bool]
        generate_test_case_rubric: Optional[bool]
        max_samples: Optional[int]
        model_options: DataGenerationModelOptions
        redact_private_content: Optional[bool]
        train_split: float
        type: Literal[DataGenerationJobType.CONVERSATIONS]

        @overload
        def __init__(
                self, 
                *, 
                generate_test_case_description: Optional[bool] = ..., 
                generate_test_case_rubric: Optional[bool] = ..., 
                max_samples: Optional[int] = ..., 
                model_options: Optional[DataGenerationModelOptions] = ..., 
                redact_private_content: Optional[bool] = ..., 
                train_split: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CosmosDBIndex(Index, discriminator='CosmosDBNoSqlVectorStore'):
        connection_name: str
        container_name: str
        database_name: str
        description: str
        embedding_configuration: EmbeddingConfiguration
        field_mapping: FieldMapping
        id: str
        name: str
        tags: dict[str, str]
        type: Literal[IndexType.COSMOS_DB]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                container_name: str, 
                database_name: str, 
                description: Optional[str] = ..., 
                embedding_configuration: EmbeddingConfiguration, 
                field_mapping: FieldMapping, 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateAsyncResponse(_Model):
        location: Optional[str]
        operation_result: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                operation_result: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateChatCompletionRequestResponseFormat(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateChatCompletionRequestResponseFormatType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        JSON_OBJECT = "json_object"
        JSON_SCHEMA = "json_schema"
        TEXT = "text"


    class azure.ai.projects.models.CreateEvalCompletionsRunDataSource(_Model):
        input_messages: Optional[Union[CreateEvalCompletionsRunDataSourceInputMessagesTemplate, CreateEvalCompletionsRunDataSourceInputMessagesItemReference]]
        model: Optional[str]
        sampling_params: Optional[CreateEvalCompletionsRunDataSourceSamplingParams]
        source: Union[EvalJsonlFileContentSource, EvalJsonlFileIdSource, EvalStoredCompletionsSource]
        type: Literal["completions"]

        @overload
        def __init__(
                self, 
                *, 
                input_messages: Optional[Union[CreateEvalCompletionsRunDataSourceInputMessagesTemplate, CreateEvalCompletionsRunDataSourceInputMessagesItemReference]] = ..., 
                model: Optional[str] = ..., 
                sampling_params: Optional[CreateEvalCompletionsRunDataSourceSamplingParams] = ..., 
                source: Union[EvalJsonlFileContentSource, EvalJsonlFileIdSource, EvalStoredCompletionsSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateEvalCompletionsRunDataSourceInputMessagesItemReference(_Model):
        item_reference: str
        type: Literal["item_reference"]

        @overload
        def __init__(
                self, 
                *, 
                item_reference: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateEvalCompletionsRunDataSourceInputMessagesTemplate(_Model):
        template: list[Union[EasyInputMessage, EvalItem]]
        type: Literal["template"]

        @overload
        def __init__(
                self, 
                *, 
                template: list[Union[EasyInputMessage, EvalItem]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateEvalCompletionsRunDataSourceSamplingParams(_Model):
        max_completion_tokens: Optional[int]
        reasoning_effort: Optional[Union[str, ReasoningEffort]]
        response_format: Optional[Union[ResponseFormatText, ResponseFormatJsonSchema, ResponseFormatJsonObject]]
        seed: Optional[int]
        temperature: Optional[float]
        tools: Optional[list[ChatCompletionTool]]
        top_p: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                max_completion_tokens: Optional[int] = ..., 
                reasoning_effort: Optional[Union[str, ReasoningEffort]] = ..., 
                response_format: Optional[Union[ResponseFormatText, ResponseFormatJsonSchema, ResponseFormatJsonObject]] = ..., 
                seed: Optional[int] = ..., 
                temperature: Optional[float] = ..., 
                tools: Optional[list[ChatCompletionTool]] = ..., 
                top_p: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateEvalJsonlRunDataSource(_Model):
        source: Union[EvalJsonlFileContentSource, EvalJsonlFileIdSource]
        type: Literal["jsonl"]

        @overload
        def __init__(
                self, 
                *, 
                source: Union[EvalJsonlFileContentSource, EvalJsonlFileIdSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateSkillVersionFromFilesBody(_Model):
        default: Optional[bool]
        files: list[Union[str, bytes, IO[str], IO[bytes], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]]], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]], Optional[str]]]]

        @overload
        def __init__(
                self, 
                *, 
                default: Optional[bool] = ..., 
                files: list[FileType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateTranscriptionResponseJsonUsage(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CreateTranscriptionResponseJsonUsageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DURATION = "duration"
        TOKENS = "tokens"


    class azure.ai.projects.models.CredentialDestination(_Model):
        headers: Optional[list[CredentialHeader]]
        inject: Optional[bool]
        match: list[CredentialMatch]

        @overload
        def __init__(
                self, 
                *, 
                headers: Optional[list[CredentialHeader]] = ..., 
                inject: Optional[bool] = ..., 
                match: list[CredentialMatch]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CredentialHeader(_Model):
        format: Optional[str]
        name: Optional[str]
        type: Optional[Union[str, CredentialHeaderType]]

        @overload
        def __init__(
                self, 
                *, 
                format: Optional[str] = ..., 
                name: Optional[str] = ..., 
                type: Optional[Union[str, CredentialHeaderType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CredentialHeaderType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BEARER = "bearer"
        RAW = "raw"


    class azure.ai.projects.models.CredentialMatch(_Model):
        host: str
        methods: Optional[list[str]]
        path: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                host: str, 
                methods: Optional[list[str]] = ..., 
                path: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CredentialRule(_Model):
        name: str
        type: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CredentialRuleIdentity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        AGENT_ON_BEHALF_OF_USER = "agent_on_behalf_of_user"


    class azure.ai.projects.models.CredentialRuleMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MASK = "mask"
        REAL = "real"


    class azure.ai.projects.models.CredentialRuleType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONNECTION = "connection"
        ENTRA = "entra"
        ENTRA_WILDCARD = "entra_wildcard"


    class azure.ai.projects.models.CredentialType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENTIC_IDENTITY_PREVIEW = "AgenticIdentityToken_Preview"
        API_KEY = "ApiKey"
        CUSTOM = "CustomKeys"
        ENTRA_ID = "AAD"
        NONE = "None"
        SAS = "SAS"


    class azure.ai.projects.models.CronTrigger(Trigger, discriminator='Cron'):
        end_time: Optional[datetime]
        expression: str
        start_time: Optional[datetime]
        time_zone: Optional[str]
        type: Literal[TriggerType.CRON]

        @overload
        def __init__(
                self, 
                *, 
                end_time: Optional[datetime] = ..., 
                expression: str, 
                start_time: Optional[datetime] = ..., 
                time_zone: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CsvEvalRunDataSource(EvalRunDataSource, discriminator='csv'):
        source: EvalCsvFileIdSource
        type: Literal["csv"]

        @overload
        def __init__(
                self, 
                *, 
                source: EvalCsvFileIdSource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CustomCredential(CustomCredentialGenerated, discriminator='CustomKeys'):
        credential_keys: Dict[str, str]
        type: Union[str, CredentialType]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.CustomGrammarFormatParam(CustomToolParamFormat, discriminator='grammar'):
        definition: str
        syntax: Union[str, GrammarSyntax1]
        type: Literal[CustomToolParamFormatType.GRAMMAR]

        @overload
        def __init__(
                self, 
                *, 
                definition: str, 
                syntax: Union[str, GrammarSyntax1]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CustomRoutineTrigger(RoutineTrigger, discriminator='custom'):
        event_name: Optional[str]
        parameters: dict[str, Any]
        provider: str
        type: Literal[RoutineTriggerType.CUSTOM]

        @overload
        def __init__(
                self, 
                *, 
                event_name: Optional[str] = ..., 
                parameters: dict[str, Any], 
                provider: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CustomTextFormatParam(CustomToolParamFormat, discriminator='text'):
        type: Literal[CustomToolParamFormatType.TEXT]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CustomToolParam(Tool, discriminator='custom'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        async_property: Optional[bool]
        defer_loading: Optional[bool]
        description: Optional[str]
        format: Optional[CustomToolParamFormat]
        name: str
        type: Literal[ToolType.CUSTOM]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                async_property: Optional[bool] = ..., 
                defer_loading: Optional[bool] = ..., 
                description: Optional[str] = ..., 
                format: Optional[CustomToolParamFormat] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CustomToolParamFormat(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.CustomToolParamFormatType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GRAMMAR = "grammar"
        TEXT = "text"


    class azure.ai.projects.models.DailyRecurrenceSchedule(RecurrenceSchedule, discriminator='Daily'):
        hours: Optional[list[int]]
        type: Literal[RecurrenceType.DAILY]

        @overload
        def __init__(
                self, 
                *, 
                hours: Optional[list[int]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationJob(_Model):
        created_at: datetime
        error: Optional[ApiError]
        finished_at: Optional[datetime]
        generation_configuration: DataGenerationJobConfiguration
        id: str
        name: str
        result: Optional[DataGenerationJobResult]
        scenario: str
        sources: list[DataGenerationJobSource]
        status: Union[str, JobStatus]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                scenario: str, 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationJobConfiguration(_Model):
        model_options: Optional[DataGenerationModelOptions]
        train_split: Optional[float]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                model_options: Optional[DataGenerationModelOptions] = ..., 
                train_split: Optional[float] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationJobInputs(_Model):
        generation_configuration: DataGenerationJobConfiguration
        name: str
        scenario: str
        sources: list[DataGenerationJobSource]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                scenario: str, 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationJobOutput(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationJobOutputType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATASET = "dataset"
        FILE = "file"


    class azure.ai.projects.models.DataGenerationJobOutputWriteMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MERGE = "merge"
        OVERWRITE = "overwrite"


    class azure.ai.projects.models.DataGenerationJobResult(_Model):
        generated_samples: int
        outputs: Optional[list[DataGenerationJobOutput]]
        token_usage: Optional[DataGenerationTokenUsage]
        warnings: Optional[list[DataGenerationWarning]]

        @overload
        def __init__(
                self, 
                *, 
                generated_samples: int, 
                outputs: Optional[list[DataGenerationJobOutput]] = ..., 
                token_usage: Optional[DataGenerationTokenUsage] = ..., 
                warnings: Optional[list[DataGenerationWarning]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationJobScenario(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EVALUATION = "evaluation"
        REINFORCEMENT_FINETUNING_PREVIEW = "reinforcement_finetuning_preview"
        SUPERVISED_FINETUNING_PREVIEW = "supervised_finetuning_preview"


    class azure.ai.projects.models.DataGenerationJobSource(_Model):
        description: Optional[str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationJobSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        FILE = "file"
        PROMPT = "prompt"
        TRACES = "traces"


    class azure.ai.projects.models.DataGenerationJobType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONVERSATIONS = "conversations"
        SIMPLE_QNA = "simple_qna"
        SIMULATION_SEED = "simulation_seed"
        TOOL_USE = "tool_use"
        TRACES = "traces"


    class azure.ai.projects.models.DataGenerationModelOptions(_Model):
        model: str

        @overload
        def __init__(
                self, 
                *, 
                model: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationTokenUsage(_Model):
        completion_tokens: int
        prompt_tokens: int
        total_tokens: int


    class azure.ai.projects.models.DataGenerationWarning(_Model):
        code: Optional[Union[str, DataGenerationWarningCode]]
        message: str

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[Union[str, DataGenerationWarningCode]] = ..., 
                message: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DataGenerationWarningCode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        TEST_CASE_DESCRIPTION_GENERATION_INCOMPLETE = "test_case_description_generation_incomplete"


    class azure.ai.projects.models.DatasetCredential(_Model):
        blob_reference: BlobReference

        @overload
        def __init__(
                self, 
                *, 
                blob_reference: BlobReference
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DatasetDataGenerationJobOutput(DataGenerationJobOutput, discriminator='dataset'):
        description: Optional[str]
        id: Optional[str]
        name: Optional[str]
        tags: Optional[dict[str, str]]
        type: Literal[DataGenerationJobOutputType.DATASET]
        version: Optional[str]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DatasetEvaluationRuleAction(EvaluationRuleAction, discriminator='datasetEvaluation'):
        eval_id: str
        evaluation_level: Optional[Union[str, EvaluationLevel]]
        source: DatasetEvaluationSource
        type: Literal[EvaluationRuleActionType.DATASET_EVALUATION]

        @overload
        def __init__(
                self, 
                *, 
                eval_id: str, 
                evaluation_level: Optional[Union[str, EvaluationLevel]] = ..., 
                source: DatasetEvaluationSource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DatasetEvaluatorGenerationJobSource(EvaluatorGenerationJobSource, discriminator='dataset'):
        description: Optional[str]
        name: str
        type: Literal[EvaluatorGenerationJobSourceType.DATASET]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DatasetGenerationLROPoller(LROPoller[DataGenerationJobResult]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: PollingMethod[DataGenerationJobResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> DatasetGenerationLROPoller: ...


    class azure.ai.projects.models.DatasetReference(_Model):
        name: str
        version: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DatasetType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        URI_FILE = "uri_file"
        URI_FOLDER = "uri_folder"


    class azure.ai.projects.models.DatasetVersion(_Model):
        connection_name: Optional[str]
        data_uri: str
        description: Optional[str]
        id: Optional[str]
        is_reference: Optional[bool]
        name: str
        tags: Optional[dict[str, str]]
        type: str
        version: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                data_uri: str, 
                description: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DayOfWeek(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FRIDAY = "Friday"
        MONDAY = "Monday"
        SATURDAY = "Saturday"
        SUNDAY = "Sunday"
        THURSDAY = "Thursday"
        TUESDAY = "Tuesday"
        WEDNESDAY = "Wednesday"


    class azure.ai.projects.models.DecisionResponse(_Model):
        answers: list[AnswerResource]
        model: str
        usage: ResponseUsageResource

        @overload
        def __init__(
                self, 
                *, 
                answers: list[AnswerResource], 
                model: str, 
                usage: ResponseUsageResource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DefinitionUpdatedDiagnosticChange(EvaluatorDiagnostic, discriminator='definition_updated'):
        actor: EvaluatorDiagnosticActor
        change_type: Union[str, EvaluatorDiagnosticChangeType]
        evaluator_version: str
        explanation: str
        field_changes: list[EvaluatorFieldChange]
        id: str
        occurred_at: datetime
        type: Literal[EvaluatorDiagnosticType.DEFINITION_UPDATED]

        @overload
        def __init__(
                self, 
                *, 
                actor: EvaluatorDiagnosticActor, 
                change_type: Union[str, EvaluatorDiagnosticChangeType], 
                evaluator_version: str, 
                explanation: Optional[str] = ..., 
                field_changes: list[EvaluatorFieldChange], 
                id: str, 
                occurred_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DeleteAgentResponse(_Model):
        deleted: bool
        name: str
        object: Literal[AgentObjectType.AGENT_DELETED]

        @overload
        def __init__(
                self, 
                *, 
                deleted: bool, 
                name: str, 
                object: Literal[AgentObjectType.AGENT_DELETED]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DeleteAgentVersionResponse(_Model):
        deleted: bool
        name: str
        object: Literal[AgentObjectType.AGENT_VERSION_DELETED]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                deleted: bool, 
                name: str, 
                object: Literal[AgentObjectType.AGENT_VERSION_DELETED], 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DeleteMemoryResult(_Model):
        deleted: bool
        memory_id: str
        object: Literal[MemoryStoreObjectType.MEMORY_DELETED]

        @overload
        def __init__(
                self, 
                *, 
                deleted: bool, 
                memory_id: str, 
                object: Literal[MemoryStoreObjectType.MEMORY_DELETED]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DeleteMemoryStoreResult(_Model):
        deleted: bool
        name: str
        object: Literal[MemoryStoreObjectType.MEMORY_STORE_DELETED]

        @overload
        def __init__(
                self, 
                *, 
                deleted: bool, 
                name: str, 
                object: Literal[MemoryStoreObjectType.MEMORY_STORE_DELETED]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DeleteSkillResult(_Model):
        deleted: bool
        id: str
        name: str

        @overload
        def __init__(
                self, 
                *, 
                deleted: bool, 
                id: str, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DeleteSkillVersionResult(_Model):
        deleted: bool
        id: str
        name: str
        version: str

        @overload
        def __init__(
                self, 
                *, 
                deleted: bool, 
                id: str, 
                name: str, 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Deployment(_Model):
        name: str
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DeploymentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MODEL_DEPLOYMENT = "ModelDeployment"


    class azure.ai.projects.models.DigitalWorkerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        M365 = "m365"


    class azure.ai.projects.models.Dimension(_Model):
        allowed: Optional[bool]
        always_applicable: Optional[bool]
        description: str
        generated_weight: Optional[int]
        id: str
        weight: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                allowed: Optional[bool] = ..., 
                always_applicable: Optional[bool] = ..., 
                description: str, 
                id: str, 
                weight: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DimensionAddedDiagnosticChange(EvaluatorDiagnostic, discriminator='dimension_added'):
        actor: EvaluatorDiagnosticActor
        after: Dimension
        change_type: Union[str, EvaluatorDiagnosticChangeType]
        changed_fields: Optional[list[str]]
        dimension_id: str
        evaluator_version: str
        explanation: str
        id: str
        occurred_at: datetime
        type: Literal[EvaluatorDiagnosticType.DIMENSION_ADDED]

        @overload
        def __init__(
                self, 
                *, 
                actor: EvaluatorDiagnosticActor, 
                after: Dimension, 
                change_type: Union[str, EvaluatorDiagnosticChangeType], 
                changed_fields: Optional[list[str]] = ..., 
                dimension_id: str, 
                evaluator_version: str, 
                explanation: Optional[str] = ..., 
                id: str, 
                occurred_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DimensionRemovedDiagnosticChange(EvaluatorDiagnostic, discriminator='dimension_removed'):
        actor: EvaluatorDiagnosticActor
        before: Dimension
        change_type: Union[str, EvaluatorDiagnosticChangeType]
        changed_fields: Optional[list[str]]
        dimension_id: str
        evaluator_version: str
        explanation: str
        id: str
        occurred_at: datetime
        type: Literal[EvaluatorDiagnosticType.DIMENSION_REMOVED]

        @overload
        def __init__(
                self, 
                *, 
                actor: EvaluatorDiagnosticActor, 
                before: Dimension, 
                change_type: Union[str, EvaluatorDiagnosticChangeType], 
                changed_fields: Optional[list[str]] = ..., 
                dimension_id: str, 
                evaluator_version: str, 
                explanation: Optional[str] = ..., 
                id: str, 
                occurred_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DimensionUpdatedDiagnosticChange(EvaluatorDiagnostic, discriminator='dimension_updated'):
        actor: EvaluatorDiagnosticActor
        after: Dimension
        before: Dimension
        change_type: Union[str, EvaluatorDiagnosticChangeType]
        changed_fields: Optional[list[str]]
        dimension_id: str
        evaluator_version: str
        explanation: str
        id: str
        occurred_at: datetime
        type: Literal[EvaluatorDiagnosticType.DIMENSION_UPDATED]

        @overload
        def __init__(
                self, 
                *, 
                actor: EvaluatorDiagnosticActor, 
                after: Dimension, 
                before: Dimension, 
                change_type: Union[str, EvaluatorDiagnosticChangeType], 
                changed_fields: Optional[list[str]] = ..., 
                dimension_id: str, 
                evaluator_version: str, 
                explanation: Optional[str] = ..., 
                id: str, 
                occurred_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DispatchRoutineResult(_Model):
        action_correlation_id: Optional[str]
        dispatch_id: Optional[str]
        task_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                action_correlation_id: Optional[str] = ..., 
                dispatch_id: Optional[str] = ..., 
                task_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.DistributionConfiguration(_Model):
        distribution_type: str

        @overload
        def __init__(
                self, 
                *, 
                distribution_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EasyInputMessage(_Model):
        content: Union[str, list[InputContent]]
        phase: Optional[Union[str, MessagePhase]]
        role: Literal["user", "assistant", "system", "developer"]
        status: Optional[Literal["in_progress", "completed", "incomplete"]]
        type: Literal[InputItemType.MESSAGE]

        @overload
        def __init__(
                self, 
                *, 
                content: Union[str, list[InputContent]], 
                phase: Optional[Union[str, MessagePhase]] = ..., 
                role: Literal["user", "assistant", "system", "developer"], 
                status: Optional[Literal[in_progress, completed, incomplete]] = ..., 
                type: Literal[InputItemType.MESSAGE]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EgressPolicy(_Model):
        credential_rules: Optional[list[CredentialRule]]

        @overload
        def __init__(
                self, 
                *, 
                credential_rules: Optional[list[CredentialRule]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EmbeddingConfiguration(_Model):
        embedding_field: str
        model_deployment_name: str

        @overload
        def __init__(
                self, 
                *, 
                embedding_field: str, 
                model_deployment_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EmptyModelParam(_Model):


    class azure.ai.projects.models.EndpointBasedEvaluatorDefinition(EvaluatorDefinition, discriminator='endpoint'):
        connection_name: str
        data_schema: dict[str, any]
        init_parameters: dict[str, any]
        metrics: dict[str, EvaluatorMetric]
        schema_version: Optional[Union[str, EndpointEvaluatorSchemaVersion]]
        type: Literal[EvaluatorDefinitionType.ENDPOINT]

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                data_schema: Optional[dict[str, Any]] = ..., 
                init_parameters: Optional[dict[str, Any]] = ..., 
                metrics: Optional[dict[str, EvaluatorMetric]] = ..., 
                schema_version: Optional[Union[str, EndpointEvaluatorSchemaVersion]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EndpointEvaluatorSchemaVersion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        V0_0_1 = "0.0.1"
        V0_0_2 = "0.0.2"


    class azure.ai.projects.models.EntraAuthorizationScheme(AgentEndpointAuthorizationScheme, discriminator='Entra'):
        type: Literal[AgentEndpointAuthorizationSchemeType.ENTRA]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EntraCredentialRule(CredentialRule, discriminator='entra'):
        destinations: Optional[list[CredentialDestination]]
        identity: Union[str, CredentialRuleIdentity]
        mode: Union[str, CredentialRuleMode]
        name: str
        resource: str
        scopes: Optional[list[str]]
        type: Literal[CredentialRuleType.ENTRA]

        @overload
        def __init__(
                self, 
                *, 
                destinations: Optional[list[CredentialDestination]] = ..., 
                identity: Union[str, CredentialRuleIdentity], 
                mode: Union[str, CredentialRuleMode], 
                name: str, 
                resource: str, 
                scopes: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EntraIDCredentials(BaseCredentials, discriminator='AAD'):
        type: Literal[CredentialType.ENTRA_ID]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EntraWildcardCredentialRule(CredentialRule, discriminator='entra_wildcard'):
        destinations: Optional[list[CredentialDestination]]
        identity: Union[str, CredentialRuleIdentity]
        mode: Union[str, CredentialRuleMode]
        name: str
        type: Literal[CredentialRuleType.ENTRA_WILDCARD]

        @overload
        def __init__(
                self, 
                *, 
                destinations: Optional[list[CredentialDestination]] = ..., 
                identity: Union[str, CredentialRuleIdentity], 
                mode: Union[str, CredentialRuleMode], 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalCsvFileIdSource(TypedDict, total=False):
        id: Required[str]
        type: Required[Literal["file_id"]]


    class azure.ai.projects.models.EvalCsvRunDataSource(TypedDict, total=False):
        source: Required[EvalCsvFileIdSource]
        type: Required[Literal["csv"]]


    class azure.ai.projects.models.EvalItem(_Model):
        content: EvalItemContent
        role: Literal["user", "assistant", "system", "developer"]
        type: Optional[Literal["message"]]

        @overload
        def __init__(
                self, 
                *, 
                content: EvalItemContent, 
                role: Literal["user", "assistant", "system", "developer"], 
                type: Optional[Literal[message]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalItemContentItemObject(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalItemContentItemObjectInputTextContent(EvalItemContentItemObject, discriminator='input_text'):
        prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig]
        text: str
        type: Literal[EvalItemContentItemObjectType.INPUT_TEXT]

        @overload
        def __init__(
                self, 
                *, 
                prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig] = ..., 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalItemContentItemObjectType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INPUT_AUDIO = "input_audio"
        INPUT_IMAGE = "input_image"
        INPUT_TEXT = "input_text"
        OUTPUT_TEXT = "output_text"


    class azure.ai.projects.models.EvalItemContentOutputText(EvalItemContentItemObject, discriminator='output_text'):
        text: str
        type: Literal[EvalItemContentItemObjectType.OUTPUT_TEXT]

        @overload
        def __init__(
                self, 
                *, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalItemInputImage(EvalItemContentItemObject, discriminator='input_image'):
        detail: Optional[str]
        image_url: str
        type: Literal[EvalItemContentItemObjectType.INPUT_IMAGE]

        @overload
        def __init__(
                self, 
                *, 
                detail: Optional[str] = ..., 
                image_url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalJsonlFileContentSource(_Model):
        content: list[EvalJsonlFileContentSourceContent]
        type: Literal["file_content"]

        @overload
        def __init__(
                self, 
                *, 
                content: list[EvalJsonlFileContentSourceContent]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalJsonlFileContentSourceContent(_Model):
        item: dict[str, Any]
        sample: Optional[dict[str, Any]]

        @overload
        def __init__(
                self, 
                *, 
                item: dict[str, Any], 
                sample: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalJsonlFileIdSource(_Model):
        id: str
        type: Literal["file_id"]

        @overload
        def __init__(
                self, 
                *, 
                id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalResult(_Model):
        name: str
        passed: bool
        score: float
        type: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                passed: bool, 
                score: float, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalRunDataSource(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalRunResultCompareItem(_Model):
        delta_estimate: float
        p_value: float
        treatment_effect: Union[str, TreatmentEffectType]
        treatment_run_id: str
        treatment_run_summary: EvalRunResultSummary

        @overload
        def __init__(
                self, 
                *, 
                delta_estimate: float, 
                p_value: float, 
                treatment_effect: Union[str, TreatmentEffectType], 
                treatment_run_id: str, 
                treatment_run_summary: EvalRunResultSummary
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalRunResultComparison(_Model):
        baseline_run_summary: EvalRunResultSummary
        compare_items: list[EvalRunResultCompareItem]
        evaluator: str
        metric: str
        testing_criteria: str

        @overload
        def __init__(
                self, 
                *, 
                baseline_run_summary: EvalRunResultSummary, 
                compare_items: list[EvalRunResultCompareItem], 
                evaluator: str, 
                metric: str, 
                testing_criteria: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalRunResultSummary(_Model):
        average: float
        run_id: str
        sample_count: int
        standard_deviation: float

        @overload
        def __init__(
                self, 
                *, 
                average: float, 
                run_id: str, 
                sample_count: int, 
                standard_deviation: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvalStoredCompletionsSource(_Model):
        created_after: Optional[int]
        created_before: Optional[int]
        limit: Optional[int]
        metadata: Optional[Metadata]
        model: Optional[str]
        type: Literal["stored_completions"]

        @overload
        def __init__(
                self, 
                *, 
                created_after: Optional[int] = ..., 
                created_before: Optional[int] = ..., 
                limit: Optional[int] = ..., 
                metadata: Optional[Metadata] = ..., 
                model: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationAzureStandardVoiceModelConfiguration(EvaluationVoiceModelConfiguration, discriminator='azure-standard'):
        name: str
        temperature: Optional[float]
        type: Literal["azure-standard"]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                temperature: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationComparisonInsightRequest(InsightRequest, discriminator='EvaluationComparison'):
        baseline_run_id: str
        eval_id: str
        treatment_run_ids: list[str]
        type: Literal[InsightType.EVALUATION_COMPARISON]

        @overload
        def __init__(
                self, 
                *, 
                baseline_run_id: str, 
                eval_id: str, 
                treatment_run_ids: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationComparisonInsightResult(InsightResult, discriminator='EvaluationComparison'):
        comparisons: list[EvalRunResultComparison]
        method: str
        type: Literal[InsightType.EVALUATION_COMPARISON]

        @overload
        def __init__(
                self, 
                *, 
                comparisons: list[EvalRunResultComparison], 
                method: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationDataGenerationJob(DataGenerationJob, discriminator='evaluation'):
        created_at: datetime
        error: ApiError
        finished_at: datetime
        generation_configuration: DataGenerationJobConfiguration
        id: str
        name: str
        output_configuration: Optional[EvaluationDataGenerationJobOutputConfiguration]
        result: DataGenerationJobResult
        scenario: Literal[DataGenerationJobScenario.EVALUATION]
        sources: list[DataGenerationJobSource]
        status: Union[str, JobStatus]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                output_configuration: Optional[EvaluationDataGenerationJobOutputConfiguration] = ..., 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationDataGenerationJobInputs(DataGenerationJobInputs, discriminator='evaluation'):
        generation_configuration: DataGenerationJobConfiguration
        name: str
        output_configuration: Optional[EvaluationDataGenerationJobOutputConfiguration]
        scenario: Literal[DataGenerationJobScenario.EVALUATION]
        sources: list[DataGenerationJobSource]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                output_configuration: Optional[EvaluationDataGenerationJobOutputConfiguration] = ..., 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationDataGenerationJobOutputConfiguration(_Model):
        description: Optional[str]
        name: Optional[str]
        tags: Optional[dict[str, str]]
        write_mode: Optional[Union[str, DataGenerationJobOutputWriteMode]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                write_mode: Optional[Union[str, DataGenerationJobOutputWriteMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONVERSATION = "conversation"
        TURN = "turn"


    class azure.ai.projects.models.EvaluationModelConfiguration(_Model):
        model: str
        sampling_params: Optional[ModelSamplingParams]
        voice_model: Optional[EvaluationVoiceModelConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                model: str, 
                sampling_params: Optional[ModelSamplingParams] = ..., 
                voice_model: Optional[EvaluationVoiceModelConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationResultSample(InsightSample, discriminator='EvaluationResultSample'):
        correlation_info: dict[str, any]
        evaluation_result: EvalResult
        features: dict[str, any]
        id: str
        type: Literal[SampleType.EVALUATION_RESULT_SAMPLE]

        @overload
        def __init__(
                self, 
                *, 
                correlation_info: dict[str, Any], 
                evaluation_result: EvalResult, 
                features: dict[str, Any], 
                id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationRule(_Model):
        action: EvaluationRuleAction
        description: Optional[str]
        display_name: Optional[str]
        enabled: bool
        error: Optional[ODataV4Format]
        event_type: Union[str, EvaluationRuleEventType]
        filter: Optional[EvaluationRuleFilter]
        id: str
        provisioning_status: Optional[Union[str, ScheduleProvisioningStatus]]
        schedule: Optional[Trigger]
        system_data: dict[str, str]

        @overload
        def __init__(
                self, 
                *, 
                action: EvaluationRuleAction, 
                description: Optional[str] = ..., 
                display_name: Optional[str] = ..., 
                enabled: bool, 
                event_type: Union[str, EvaluationRuleEventType], 
                filter: Optional[EvaluationRuleFilter] = ..., 
                schedule: Optional[Trigger] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationRuleAction(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationRuleActionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONTINUOUS_EVALUATION = "continuousEvaluation"
        DATASET_EVALUATION = "datasetEvaluation"
        HUMAN_EVALUATION_PREVIEW = "humanEvaluationPreview"
        TRACE_EVALUATION = "traceEvaluation"


    class azure.ai.projects.models.EvaluationRuleEventType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MANUAL = "manual"
        RESPONSE_COMPLETED = "responseCompleted"
        TIMER_TRIGGER = "timerTrigger"


    class azure.ai.projects.models.EvaluationRuleFilter(_Model):
        agent_name: str

        @overload
        def __init__(
                self, 
                *, 
                agent_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationRunClusterInsightRequest(InsightRequest, discriminator='EvaluationRunClusterInsight'):
        eval_id: str
        model_configuration: Optional[InsightModelConfiguration]
        run_ids: list[str]
        type: Literal[InsightType.EVALUATION_RUN_CLUSTER_INSIGHT]

        @overload
        def __init__(
                self, 
                *, 
                eval_id: str, 
                model_configuration: Optional[InsightModelConfiguration] = ..., 
                run_ids: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationRunClusterInsightResult(InsightResult, discriminator='EvaluationRunClusterInsight'):
        cluster_insight: ClusterInsightResult
        type: Literal[InsightType.EVALUATION_RUN_CLUSTER_INSIGHT]

        @overload
        def __init__(
                self, 
                *, 
                cluster_insight: ClusterInsightResult
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationScheduleTask(ScheduleTask, discriminator='Evaluation'):
        configuration: dict[str, str]
        eval_id: str
        eval_run: dict[str, Any]
        type: Literal[ScheduleTaskType.EVALUATION]

        @overload
        def __init__(
                self, 
                *, 
                configuration: Optional[dict[str, str]] = ..., 
                eval_id: str, 
                eval_run: dict[str, Any]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationTarget(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationTaxonomy(_Model):
        description: Optional[str]
        id: Optional[str]
        name: str
        properties: Optional[dict[str, str]]
        tags: Optional[dict[str, str]]
        taxonomy_categories: Optional[list[TaxonomyCategory]]
        taxonomy_input: EvaluationTaxonomyInput
        version: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                properties: Optional[dict[str, str]] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                taxonomy_categories: Optional[list[TaxonomyCategory]] = ..., 
                taxonomy_input: EvaluationTaxonomyInput
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationTaxonomyInput(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluationTaxonomyInputType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        POLICY = "policy"


    class azure.ai.projects.models.EvaluationVoiceModelConfiguration(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENTS = "agents"
        QUALITY = "quality"
        SAFETY = "safety"


    class azure.ai.projects.models.EvaluatorCredentialRequest(_Model):
        blob_uri: str

        @overload
        def __init__(
                self, 
                *, 
                blob_uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorDefinition(_Model):
        data_schema: Optional[dict[str, Any]]
        init_parameters: Optional[dict[str, Any]]
        metrics: Optional[dict[str, EvaluatorMetric]]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                data_schema: Optional[dict[str, Any]] = ..., 
                init_parameters: Optional[dict[str, Any]] = ..., 
                metrics: Optional[dict[str, EvaluatorMetric]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorDefinitionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CODE = "code"
        ENDPOINT = "endpoint"
        OPENAI_GRADERS = "openai_graders"
        PROMPT = "prompt"
        PROMPT_AND_CODE = "prompt_and_code"
        RUBRIC = "rubric"
        SERVICE = "service"


    class azure.ai.projects.models.EvaluatorDiagnostic(_Model):
        change_type: Union[str, EvaluatorDiagnosticChangeType]
        evaluator_version: str
        explanation: Optional[str]
        id: str
        occurred_at: datetime
        type: str

        @overload
        def __init__(
                self, 
                *, 
                change_type: Union[str, EvaluatorDiagnosticChangeType], 
                evaluator_version: str, 
                explanation: Optional[str] = ..., 
                id: str, 
                occurred_at: datetime, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorDiagnosticActor(_Model):
        id: Optional[str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorDiagnosticActorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SERVICE = "service"
        USER = "user"


    class azure.ai.projects.models.EvaluatorDiagnosticChangeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GENERATED = "generated"
        GENERATION_COMPLETED = "generation_completed"
        HUMAN_ADDED = "human_added"
        HUMAN_CREATED = "human_created"
        HUMAN_EDITED = "human_edited"
        HUMAN_REMOVED = "human_removed"
        NOT_PRESENT_IN_GENERATED_RUBRIC = "not_present_in_generated_rubric"
        REGENERATED = "regenerated"


    class azure.ai.projects.models.EvaluatorDiagnosticType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEFINITION_UPDATED = "definition_updated"
        DIMENSION_ADDED = "dimension_added"
        DIMENSION_REMOVED = "dimension_removed"
        DIMENSION_UPDATED = "dimension_updated"
        HEALTH_COMPUTED = "health_computed"
        VERSION_CREATED = "version_created"


    class azure.ai.projects.models.EvaluatorFieldChange(_Model):
        after: dict[str, Any]
        before: dict[str, Any]
        field: str

        @overload
        def __init__(
                self, 
                *, 
                after: dict[str, Any], 
                before: dict[str, Any], 
                field: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorGenerationArtifacts(_Model):
        dataset: DatasetReference
        kinds: list[str]

        @overload
        def __init__(
                self, 
                *, 
                dataset: DatasetReference, 
                kinds: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorGenerationCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        QUALITY = "quality"
        SAFETY = "safety"


    class azure.ai.projects.models.EvaluatorGenerationInputs(_Model):
        category: Optional[Union[str, EvaluatorGenerationCategory]]
        dimensions: Optional[list[Dimension]]
        evaluator_description: Optional[str]
        evaluator_display_name: Optional[str]
        evaluator_name: str
        model: Optional[str]
        pass_threshold: Optional[float]
        scoring: Optional[RubricScoring]
        sources: list[EvaluatorGenerationJobSource]

        @overload
        def __init__(
                self, 
                *, 
                category: Optional[Union[str, EvaluatorGenerationCategory]] = ..., 
                dimensions: Optional[list[Dimension]] = ..., 
                evaluator_description: Optional[str] = ..., 
                evaluator_display_name: Optional[str] = ..., 
                evaluator_name: str, 
                model: Optional[str] = ..., 
                pass_threshold: Optional[float] = ..., 
                scoring: Optional[RubricScoring] = ..., 
                sources: list[EvaluatorGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorGenerationJob(_Model):
        category: Optional[Union[str, EvaluatorGenerationCategory]]
        created_at: datetime
        dimensions: Optional[list[Dimension]]
        error: Optional[ApiError]
        evaluator_description: Optional[str]
        evaluator_display_name: Optional[str]
        evaluator_name: str
        finished_at: Optional[datetime]
        id: str
        input_quality_warnings: Optional[list[RubricGenerationInputQualityWarning]]
        model: str
        pass_threshold: Optional[float]
        result: Optional[EvaluatorVersion]
        scoring: Optional[RubricScoring]
        sources: list[EvaluatorGenerationJobSource]
        status: Union[str, JobStatus]
        usage: Optional[EvaluatorGenerationTokenUsage]

        @overload
        def __init__(
                self, 
                *, 
                evaluator_description: Optional[str] = ..., 
                evaluator_display_name: Optional[str] = ..., 
                evaluator_name: str, 
                model: str, 
                sources: list[EvaluatorGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorGenerationJobSource(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorGenerationJobSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        DATASET = "dataset"
        PROMPT = "prompt"
        TRACES = "traces"


    class azure.ai.projects.models.EvaluatorGenerationLROPoller(LROPoller[EvaluatorVersion]):
        property details: Mapping[str, Any]    # Read-only

        def __init__(
                self, 
                client: Any, 
                initial_response: Any, 
                deserialization_callback: Any, 
                polling_method: Any
            ) -> None: ...

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: PollingMethod[EvaluatorVersion], 
                continuation_token: str, 
                **kwargs: Any
            ) -> EvaluatorGenerationLROPoller: ...


    class azure.ai.projects.models.EvaluatorGenerationTokenUsage(_Model):
        input_tokens: int
        output_tokens: int
        total_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                input_tokens: int, 
                output_tokens: int, 
                total_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorHealthConfidence(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MED = "med"


    class azure.ai.projects.models.EvaluatorHealthMetrics(_Model):
        confidence: Union[str, EvaluatorHealthConfidence]
        coverage: float
        dimension_ids: list[str]
        diversity: float
        n_dimensions: int
        negative_vs_positive: float
        overall: float
        redundant_pairs: list[list[int]]

        @overload
        def __init__(
                self, 
                *, 
                confidence: Union[str, EvaluatorHealthConfidence], 
                coverage: float, 
                dimension_ids: list[str], 
                diversity: float, 
                n_dimensions: int, 
                negative_vs_positive: float, 
                overall: float, 
                redundant_pairs: list[list[int]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorMetric(_Model):
        desirable_direction: Optional[Union[str, EvaluatorMetricDirection]]
        is_primary: Optional[bool]
        max_value: Optional[float]
        min_value: Optional[float]
        threshold: Optional[float]
        type: Optional[Union[str, EvaluatorMetricType]]

        @overload
        def __init__(
                self, 
                *, 
                desirable_direction: Optional[Union[str, EvaluatorMetricDirection]] = ..., 
                is_primary: Optional[bool] = ..., 
                max_value: Optional[float] = ..., 
                min_value: Optional[float] = ..., 
                threshold: Optional[float] = ..., 
                type: Optional[Union[str, EvaluatorMetricType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.EvaluatorMetricDirection(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DECREASE = "decrease"
        INCREASE = "increase"
        NEUTRAL = "neutral"


    class azure.ai.projects.models.EvaluatorMetricType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BOOLEAN = "boolean"
        CONTINUOUS = "continuous"
        ORDINAL = "ordinal"


    class azure.ai.projects.models.EvaluatorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BUILT_IN = "builtin"
        CUSTOM = "custom"


    class azure.ai.projects.models.EvaluatorVersion(_Model):
        categories: list[Union[str, EvaluatorCategory]]
        created_at: datetime
        created_by: str
        definition: EvaluatorDefinition
        description: Optional[str]
        display_name: Optional[str]
        evaluator_type: Union[str, EvaluatorType]
        generation_artifacts: Optional[EvaluatorGenerationArtifacts]
        generation_job_id: Optional[str]
        id: Optional[str]
        metadata: Optional[dict[str, str]]
        modified_at: datetime
        name: str
        supported_evaluation_levels: Optional[list[Union[str, EvaluationLevel]]]
        tags: Optional[dict[str, str]]
        version: str
        warnings: Optional[list[Union[str, GenerationWarningType]]]

        @overload
        def __init__(
                self, 
                *, 
                categories: list[Union[str, EvaluatorCategory]], 
                definition: EvaluatorDefinition, 
                description: Optional[str] = ..., 
                display_name: Optional[str] = ..., 
                evaluator_type: Union[str, EvaluatorType], 
                metadata: Optional[dict[str, str]] = ..., 
                supported_evaluation_levels: Optional[list[Union[str, EvaluationLevel]]] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ExternalAgentDefinition(AgentDefinition, discriminator='external'):
        kind: Literal[AgentKind.EXTERNAL]
        otel_agent_id: Optional[str]
        rai_config: RaiConfig

        @overload
        def __init__(
                self, 
                *, 
                otel_agent_id: Optional[str] = ..., 
                rai_config: Optional[RaiConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FabricDataAgentToolParameters(_Model):
        project_connections: Optional[list[ToolProjectConnection]]

        @overload
        def __init__(
                self, 
                *, 
                project_connections: Optional[list[ToolProjectConnection]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FabricIQPreviewTool(Tool, discriminator='fabric_iq_preview'):
        project_connection_id: str
        require_approval: Optional[Union[MCPToolRequireApproval, str]]
        server_label: Optional[str]
        server_url: Optional[str]
        type: Literal[ToolType.FABRIC_IQ_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                project_connection_id: str, 
                require_approval: Optional[Union[MCPToolRequireApproval, str]] = ..., 
                server_label: Optional[str] = ..., 
                server_url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FabricIQPreviewToolboxTool(ToolboxTool, discriminator='fabric_iq_preview'):
        description: str
        name: str
        project_connection_id: str
        require_approval: Optional[Union[MCPToolRequireApproval, str]]
        server_label: Optional[str]
        server_url: Optional[str]
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.FABRIC_IQ_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                project_connection_id: str, 
                require_approval: Optional[Union[MCPToolRequireApproval, str]] = ..., 
                server_label: Optional[str] = ..., 
                server_url: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FieldMapping(_Model):
        content_fields: list[str]
        filepath_field: Optional[str]
        metadata_fields: Optional[list[str]]
        title_field: Optional[str]
        url_field: Optional[str]
        vector_fields: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                content_fields: list[str], 
                filepath_field: Optional[str] = ..., 
                metadata_fields: Optional[list[str]] = ..., 
                title_field: Optional[str] = ..., 
                url_field: Optional[str] = ..., 
                vector_fields: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FileDataGenerationJobOutput(DataGenerationJobOutput, discriminator='file'):
        filename: str
        id: str
        type: Literal[DataGenerationJobOutputType.FILE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FileDataGenerationJobSource(DataGenerationJobSource, discriminator='file'):
        description: str
        id: str
        type: Literal[DataGenerationJobSourceType.FILE]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FileDatasetVersion(DatasetVersion, discriminator='uri_file'):
        connection_name: str
        data_uri: str
        description: str
        id: str
        is_reference: bool
        name: str
        tags: dict[str, str]
        type: Literal[DatasetType.URI_FILE]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                data_uri: str, 
                description: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FileInputDetail(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        HIGH = "high"
        LOW = "low"


    class azure.ai.projects.models.FileSearchTool(Tool, discriminator='file_search'):
        description: Optional[str]
        filters: Optional[Filters]
        max_num_results: Optional[int]
        name: Optional[str]
        ranking_options: Optional[RankingOptions]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.FILE_SEARCH]
        vector_store_ids: list[str]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                filters: Optional[Filters] = ..., 
                max_num_results: Optional[int] = ..., 
                name: Optional[str] = ..., 
                ranking_options: Optional[RankingOptions] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ..., 
                vector_store_ids: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FileSearchToolboxTool(ToolboxTool, discriminator='file_search'):
        description: str
        filters: Optional[Filters]
        max_num_results: Optional[int]
        name: str
        ranking_options: Optional[RankingOptions]
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.FILE_SEARCH]
        vector_store_ids: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                filters: Optional[Filters] = ..., 
                max_num_results: Optional[int] = ..., 
                name: Optional[str] = ..., 
                ranking_options: Optional[RankingOptions] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ..., 
                vector_store_ids: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FilterStrategyType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RANDOM_SAMPLING = "random_sampling"
        SMART_FILTERING = "smart_filtering"


    class azure.ai.projects.models.FixedIntervalRetryPolicy(TelephonyOutboundRetryPolicy, discriminator='fixed_interval'):
        interval: timedelta
        max_attempts: int
        type: Literal[TelephonyOutboundRetryPolicyType.FIXED_INTERVAL]

        @overload
        def __init__(
                self, 
                *, 
                interval: timedelta, 
                max_attempts: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FixedRatioVersionSelectionRule(VersionSelectionRule, discriminator='FixedRatio'):
        agent_version: str
        traffic_percentage: int
        type: Literal[VersionSelectorType.FIXED_RATIO]

        @overload
        def __init__(
                self, 
                *, 
                agent_version: str, 
                traffic_percentage: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FolderDatasetVersion(DatasetVersion, discriminator='uri_folder'):
        connection_name: str
        data_uri: str
        description: str
        id: str
        is_reference: bool
        name: str
        tags: dict[str, str]
        type: Literal[DatasetType.URI_FOLDER]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                data_uri: str, 
                description: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FoundryModelArtifactProfileCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATA_ONLY = "DataOnly"
        RUNTIME_DEPENDENT = "RuntimeDependent"
        UNKNOWN = "Unknown"


    class azure.ai.projects.models.FoundryModelArtifactProfileSignal(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_PYTHON_CODE = "CustomPythonCode"
        DYNAMIC_OPS = "DynamicOps"
        NATIVE_BINARY = "NativeBinary"
        PICKLE_DESERIALIZATION = "PickleDeserialization"
        UNKNOWN_FORMAT = "UnknownFormat"


    class azure.ai.projects.models.FoundryModelSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LOCAL_UPLOAD = "LocalUpload"
        TRAINING_JOB = "TrainingJob"


    class azure.ai.projects.models.FoundryModelWarning(_Model):
        code: Optional[Union[str, FoundryModelWarningCode]]
        message: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[Union[str, FoundryModelWarningCode]] = ..., 
                message: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FoundryModelWarningCode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RUNTIME_DEPENDENT_ARTIFACT = "RuntimeDependentArtifact"
        UNCLASSIFIED_ARTIFACT = "UnclassifiedArtifact"


    class azure.ai.projects.models.FoundryModelWeightType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DRAFT_MODEL = "DraftModel"
        FULL_WEIGHT = "FullWeight"
        LO_RA = "LoRA"


    class azure.ai.projects.models.FunctionObject(_Model):
        description: Optional[str]
        name: str
        parameters: Optional[FunctionParameters]
        strict: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                parameters: Optional[FunctionParameters] = ..., 
                strict: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FunctionParameters(_Model):


    class azure.ai.projects.models.FunctionShellToolParam(Tool, discriminator='shell'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        description: Optional[str]
        environment: Optional[FunctionShellToolParamEnvironment]
        name: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.SHELL]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                description: Optional[str] = ..., 
                environment: Optional[FunctionShellToolParamEnvironment] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FunctionShellToolParamEnvironment(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FunctionShellToolParamEnvironmentContainerReferenceParam(FunctionShellToolParamEnvironment, discriminator='container_reference'):
        container_id: str
        type: Literal[FunctionShellToolParamEnvironmentType.CONTAINER_REFERENCE]

        @overload
        def __init__(
                self, 
                *, 
                container_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FunctionShellToolParamEnvironmentLocalEnvironmentParam(FunctionShellToolParamEnvironment, discriminator='local'):
        skills: Optional[list[LocalSkillParam]]
        type: Literal[FunctionShellToolParamEnvironmentType.LOCAL]

        @overload
        def __init__(
                self, 
                *, 
                skills: Optional[list[LocalSkillParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FunctionShellToolParamEnvironmentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONTAINER_AUTO = "container_auto"
        CONTAINER_REFERENCE = "container_reference"
        LOCAL = "local"


    class azure.ai.projects.models.FunctionTool(Tool, discriminator='function'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        async_property: Optional[bool]
        defer_loading: Optional[bool]
        description: Optional[str]
        name: str
        output_schema: Optional[dict[str, Any]]
        parameters: dict[str, Any]
        strict: bool
        type: Literal[ToolType.FUNCTION]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                async_property: Optional[bool] = ..., 
                defer_loading: Optional[bool] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                output_schema: Optional[dict[str, Any]] = ..., 
                parameters: dict[str, Any], 
                strict: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.FunctionToolParam(_Model):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        async_property: Optional[bool]
        defer_loading: Optional[bool]
        description: Optional[str]
        name: str
        output_schema: Optional[dict[str, Any]]
        parameters: Optional[EmptyModelParam]
        strict: Optional[bool]
        type: Literal["function"]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                async_property: Optional[bool] = ..., 
                defer_loading: Optional[bool] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                output_schema: Optional[dict[str, Any]] = ..., 
                parameters: Optional[EmptyModelParam] = ..., 
                strict: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.GenerateVoiceAgentRequest(_Model):
        description: Optional[str]
        draft: Optional[bool]
        goal: Optional[str]
        kind: Literal[AgentKind.VOICE]
        model: Optional[str]
        model_type: Optional[Union[str, VoiceModelType]]
        name: str
        tools: Optional[list[VoiceAgentTool]]
        use_case: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                draft: Optional[bool] = ..., 
                goal: Optional[str] = ..., 
                kind: Literal[AgentKind.VOICE], 
                model: Optional[str] = ..., 
                model_type: Optional[Union[str, VoiceModelType]] = ..., 
                name: str, 
                tools: Optional[list[VoiceAgentTool]] = ..., 
                use_case: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.GenerationWarningType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INPUT_QUALITY = "input_quality"


    class azure.ai.projects.models.GitHubCopilotBuiltInTool(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FILESYSTEM_READ = "filesystem_read"
        FILESYSTEM_WRITE = "filesystem_write"
        SHELL = "shell"
        SUBAGENTS = "subagents"
        WEB = "web"


    class azure.ai.projects.models.GitHubCopilotHarness(AgentHarness, discriminator='github_copilot_preview'):
        type: Literal["github_copilot_preview"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.GitHubCopilotToolsetConfig(_Model):
        enabled: Optional[bool]
        name: Union[str, GitHubCopilotBuiltInTool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                name: Union[str, GitHubCopilotBuiltInTool]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.GitHubCopilotToolsetDefaultConfig(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.GitHubCopilotToolsetPreview(Tool, discriminator='github_copilot_toolset_preview'):
        configs: Optional[list[GitHubCopilotToolsetConfig]]
        default_config: Optional[GitHubCopilotToolsetDefaultConfig]
        type: Literal[ToolType.GITHUB_COPILOT_TOOLSET_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                configs: Optional[list[GitHubCopilotToolsetConfig]] = ..., 
                default_config: Optional[GitHubCopilotToolsetDefaultConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.GitHubIssueEvent(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLOSED = "closed"
        OPENED = "opened"


    class azure.ai.projects.models.GitHubIssueRoutineTrigger(RoutineTrigger, discriminator='github_issue'):
        connection_id: str
        issue_event: Union[str, GitHubIssueEvent]
        owner: str
        repository: str
        type: Literal[RoutineTriggerType.GITHUB_ISSUE]

        @overload
        def __init__(
                self, 
                *, 
                connection_id: str, 
                issue_event: Union[str, GitHubIssueEvent], 
                owner: str, 
                repository: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.GrammarSyntax1(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LARK = "lark"
        REGEX = "regex"


    class azure.ai.projects.models.HeaderTelemetryEndpointAuth(TelemetryEndpointAuth, discriminator='header'):
        header_name: str
        secret_id: str
        secret_key: str
        type: Literal[TelemetryEndpointAuthType.HEADER]

        @overload
        def __init__(
                self, 
                *, 
                header_name: str, 
                secret_id: str, 
                secret_key: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.HealthComputedDiagnosticChange(EvaluatorDiagnostic, discriminator='health_computed'):
        actor: EvaluatorDiagnosticActor
        change_type: Union[str, EvaluatorDiagnosticChangeType]
        evaluator_version: str
        explanation: str
        generation_job_id: str
        health: EvaluatorHealthMetrics
        id: str
        occurred_at: datetime
        type: Literal[EvaluatorDiagnosticType.HEALTH_COMPUTED]

        @overload
        def __init__(
                self, 
                *, 
                actor: EvaluatorDiagnosticActor, 
                change_type: Union[str, EvaluatorDiagnosticChangeType], 
                evaluator_version: str, 
                explanation: Optional[str] = ..., 
                generation_job_id: str, 
                health: EvaluatorHealthMetrics, 
                id: str, 
                occurred_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.HostedAgentDefinition(AgentDefinition, discriminator='hosted'):
        code_configuration: Optional[CodeConfiguration]
        container_configuration: Optional[ContainerConfiguration]
        cpu: str
        egress_policy: Optional[EgressPolicy]
        enable_memory_snapshot: Optional[bool]
        environment_variables: Optional[dict[str, str]]
        kind: Literal[AgentKind.HOSTED]
        memory: str
        protocol_versions: Optional[list[ProtocolVersionRecord]]
        rai_config: RaiConfig
        session_configuration: Optional[SessionConfiguration]
        telemetry_config: Optional[TelemetryConfig]

        @overload
        def __init__(
                self, 
                *, 
                code_configuration: Optional[CodeConfiguration] = ..., 
                container_configuration: Optional[ContainerConfiguration] = ..., 
                cpu: str, 
                egress_policy: Optional[EgressPolicy] = ..., 
                enable_memory_snapshot: Optional[bool] = ..., 
                environment_variables: Optional[dict[str, str]] = ..., 
                memory: str, 
                protocol_versions: Optional[list[ProtocolVersionRecord]] = ..., 
                rai_config: Optional[RaiConfig] = ..., 
                session_configuration: Optional[SessionConfiguration] = ..., 
                telemetry_config: Optional[TelemetryConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.HourlyRecurrenceSchedule(RecurrenceSchedule, discriminator='Hourly'):
        type: Literal[RecurrenceType.HOURLY]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.HumanEvaluationPreviewRuleAction(EvaluationRuleAction, discriminator='humanEvaluationPreview'):
        template_id: str
        type: Literal[EvaluationRuleActionType.HUMAN_EVALUATION_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                template_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.HybridSearchOptions(_Model):
        embedding_weight: float
        text_weight: float

        @overload
        def __init__(
                self, 
                *, 
                embedding_weight: float, 
                text_weight: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ImageDetail(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        HIGH = "high"
        LOW = "low"
        ORIGINAL = "original"


    class azure.ai.projects.models.ImageGenAction(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        EDIT = "edit"
        GENERATE = "generate"


    class azure.ai.projects.models.ImageGenTool(Tool, discriminator='image_generation'):
        action: Optional[Union[str, ImageGenAction]]
        background: Optional[Literal["transparent", "opaque", "auto"]]
        complexity: Optional[Literal["low", "medium", "high"]]
        description: Optional[str]
        frame_count: Optional[int]
        frame_duration_ms: Optional[int]
        input_fidelity: Optional[Union[str, InputFidelity]]
        input_image_mask: Optional[ImageGenToolInputImageMask]
        model: Optional[Union[Literal["gpt-image-1"], Literal["gpt-image-1-mini"], Literal["gpt-image-2"], Literal["gpt-image-2-2026-04-21"], Literal["gpt-image-5-sunburst"], Literal["gpt-image-5-sunburst-2026-09-08"], Literal["gpt-image-5-flare"], Literal["gpt-image-5-flare-2026-09-08"], Literal["gpt-image-6-sunburst"], Literal["gpt-image-6-flare"], Literal["gpt-image-5"], Literal["chatgpt-image-latest"], str]]
        moderation: Optional[Literal["auto", "low"]]
        name: Optional[str]
        output_compression: Optional[int]
        output_format: Optional[Literal["png", "webp", "jpeg", "gif", "svg"]]
        partial_images: Optional[int]
        quality: Optional[Literal["low", "medium", "high", "xhigh", "max", "auto"]]
        size: Optional[Union[Literal["1024x1024"], Literal["1024x1536"], Literal["1536x1024"], Literal["auto"], str]]
        svg: Optional[SvgParam]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.IMAGE_GENERATION]

        @overload
        def __init__(
                self, 
                *, 
                action: Optional[Union[str, ImageGenAction]] = ..., 
                background: Optional[Literal[transparent, opaque, auto]] = ..., 
                complexity: Optional[Literal[low, medium, high]] = ..., 
                description: Optional[str] = ..., 
                frame_count: Optional[int] = ..., 
                frame_duration_ms: Optional[int] = ..., 
                input_fidelity: Optional[Union[str, InputFidelity]] = ..., 
                input_image_mask: Optional[ImageGenToolInputImageMask] = ..., 
                model: Optional[Union[Literal[gpt-image-1], Literal[gpt-image-1-mini], Literal[gpt-image-2], Literal[gpt-image-2-2026-04-21], Literal[gpt-image-5-sunburst], Literal[gpt-image-5-sunburst-2026-09-08], Literal[gpt-image-5-flare], Literal[gpt-image-5-flare-2026-09-08], Literal[gpt-image-6-sunburst], Literal[gpt-image-6-flare], Literal[gpt-image-5], Literal[chatgpt-image-latest], str]] = ..., 
                moderation: Optional[Literal[auto, low]] = ..., 
                name: Optional[str] = ..., 
                output_compression: Optional[int] = ..., 
                output_format: Optional[Literal[png, webp, jpeg, gif, svg]] = ..., 
                partial_images: Optional[int] = ..., 
                quality: Optional[Literal[low, medium, high, xhigh, max, auto]] = ..., 
                size: Optional[Union[Literal[1024x1024], Literal[1024x1536], Literal[1536x1024], Literal[auto], str]] = ..., 
                svg: Optional[SvgParam] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ImageGenToolInputImageMask(_Model):
        file_id: Optional[str]
        image_url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                file_id: Optional[str] = ..., 
                image_url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ImmediateSchedule(TelephonyCampaignSchedule, discriminator='immediate'):
        expires_at: datetime
        type: Literal[TelephonyCampaignScheduleType.IMMEDIATE]

        @overload
        def __init__(
                self, 
                *, 
                expires_at: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Index(_Model):
        description: Optional[str]
        id: Optional[str]
        name: str
        tags: Optional[dict[str, str]]
        type: str
        version: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.IndexType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_SEARCH = "AzureSearch"
        COSMOS_DB = "CosmosDBNoSqlVectorStore"
        MANAGED_AZURE_SEARCH = "ManagedAzureSearch"


    class azure.ai.projects.models.InlineSkillParam(ContainerSkill, discriminator='inline'):
        description: str
        name: str
        source: InlineSkillSourceParam
        type: Literal[ContainerSkillType.INLINE]

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                name: str, 
                source: InlineSkillSourceParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InlineSkillSourceParam(_Model):
        data: str
        media_type: Literal["application/zip"]
        type: Literal["base64"]

        @overload
        def __init__(
                self, 
                *, 
                data: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InlineVoiceSubagent(_Model):
        audio_output: Optional[VoiceAgentVoiceConfig]
        display_description: str
        handoff_conditions: Optional[list[VoiceAgentHandoffCondition]]
        id: str
        inherit_base_instructions: Optional[bool]
        instructions: Optional[str]
        interface: Literal["voice"]
        interim_response: Optional[VoiceAgentInterimResponseConfig]
        max_response_output_tokens: Optional[VoiceAgentHandoffMaxOutputTokens]
        model: Optional[str]
        parallel_tool_calls: Optional[bool]
        reasoning_effort: Optional[Union[str, VoiceAgentHandoffReasoningEffort]]
        source: Literal["inline"]
        temperature: Optional[float]
        tool_choice: Optional[VoiceAgentToolChoice]
        tools: Optional[list[VoiceAgentTool]]
        voice_adaptation: Optional[VoiceAgentHandoffVoiceAdaptation]

        @overload
        def __init__(
                self, 
                *, 
                audio_output: Optional[VoiceAgentVoiceConfig] = ..., 
                display_description: str, 
                handoff_conditions: Optional[list[VoiceAgentHandoffCondition]] = ..., 
                id: str, 
                inherit_base_instructions: Optional[bool] = ..., 
                instructions: Optional[str] = ..., 
                interim_response: Optional[VoiceAgentInterimResponseConfig] = ..., 
                max_response_output_tokens: Optional[VoiceAgentHandoffMaxOutputTokens] = ..., 
                model: Optional[str] = ..., 
                parallel_tool_calls: Optional[bool] = ..., 
                reasoning_effort: Optional[Union[str, VoiceAgentHandoffReasoningEffort]] = ..., 
                temperature: Optional[float] = ..., 
                tool_choice: Optional[VoiceAgentToolChoice] = ..., 
                tools: Optional[list[VoiceAgentTool]] = ..., 
                voice_adaptation: Optional[VoiceAgentHandoffVoiceAdaptation] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InputAudio(EvalItemContentItemObject, discriminator='input_audio'):
        input_audio: InputAudioInputAudio
        type: Literal[EvalItemContentItemObjectType.INPUT_AUDIO]

        @overload
        def __init__(
                self, 
                *, 
                input_audio: InputAudioInputAudio
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InputAudioInputAudio(_Model):
        data: str
        format: Literal["mp3", "wav"]

        @overload
        def __init__(
                self, 
                *, 
                data: str, 
                format: Literal["mp3", "wav"]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InputContent(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InputContentInputFileContent(InputContent, discriminator='input_file'):
        detail: Optional[Union[str, FileInputDetail]]
        file_data: Optional[str]
        file_id: Optional[str]
        file_url: Optional[str]
        filename: Optional[str]
        prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig]
        type: Literal[InputContentType.INPUT_FILE]

        @overload
        def __init__(
                self, 
                *, 
                detail: Optional[Union[str, FileInputDetail]] = ..., 
                file_data: Optional[str] = ..., 
                file_id: Optional[str] = ..., 
                file_url: Optional[str] = ..., 
                filename: Optional[str] = ..., 
                prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InputContentInputImageContent(InputContent, discriminator='input_image'):
        detail: Union[str, ImageDetail]
        file_id: Optional[str]
        image_url: Optional[str]
        prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig]
        type: Literal[InputContentType.INPUT_IMAGE]

        @overload
        def __init__(
                self, 
                *, 
                detail: Union[str, ImageDetail], 
                file_id: Optional[str] = ..., 
                image_url: Optional[str] = ..., 
                prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InputContentInputTextContent(InputContent, discriminator='input_text'):
        prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig]
        text: str
        type: Literal[InputContentType.INPUT_TEXT]

        @overload
        def __init__(
                self, 
                *, 
                prompt_cache_breakpoint: Optional[PromptCacheBreakpointConfig] = ..., 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InputContentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INPUT_FILE = "input_file"
        INPUT_IMAGE = "input_image"
        INPUT_TEXT = "input_text"


    class azure.ai.projects.models.InputFidelity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"


    class azure.ai.projects.models.InputItemType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADDITIONAL_TOOLS = "additional_tools"
        APPLY_PATCH_CALL = "apply_patch_call"
        APPLY_PATCH_CALL_OUTPUT = "apply_patch_call_output"
        CODE_INTERPRETER_CALL = "code_interpreter_call"
        COMPACTION = "compaction"
        COMPUTER_CALL = "computer_call"
        COMPUTER_CALL_OUTPUT = "computer_call_output"
        CONFIGURATION_UPDATE = "configuration_update"
        CUSTOM_TOOL_CALL = "custom_tool_call"
        CUSTOM_TOOL_CALL_OUTPUT = "custom_tool_call_output"
        FILE_SEARCH_CALL = "file_search_call"
        FUNCTION_CALL = "function_call"
        FUNCTION_CALL_OUTPUT = "function_call_output"
        IMAGE_GENERATION_CALL = "image_generation_call"
        ITEM_REFERENCE = "item_reference"
        LOCAL_SHELL_CALL = "local_shell_call"
        LOCAL_SHELL_CALL_OUTPUT = "local_shell_call_output"
        MCP_APPROVAL_REQUEST = "mcp_approval_request"
        MCP_APPROVAL_RESPONSE = "mcp_approval_response"
        MCP_CALL = "mcp_call"
        MCP_LIST_TOOLS = "mcp_list_tools"
        MESSAGE = "message"
        OUTPUT_MESSAGE = "output_message"
        REASONING = "reasoning"
        SHELL_CALL = "shell_call"
        SHELL_CALL_OUTPUT = "shell_call_output"
        TOOL_SEARCH_CALL = "tool_search_call"
        TOOL_SEARCH_OUTPUT = "tool_search_output"
        WEB_SEARCH_CALL = "web_search_call"


    class azure.ai.projects.models.InputTokensDetailsResource(_Model):
        cache_write_tokens: int
        cached_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                cache_write_tokens: int, 
                cached_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Insight(_Model):
        display_name: str
        insight_id: str
        metadata: InsightsMetadata
        request: InsightRequest
        result: Optional[InsightResult]
        state: Union[str, OperationState]

        @overload
        def __init__(
                self, 
                *, 
                display_name: str, 
                request: InsightRequest
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightCluster(_Model):
        description: str
        id: str
        label: str
        samples: Optional[list[InsightSample]]
        sub_clusters: Optional[list[InsightCluster]]
        suggestion: str
        suggestion_title: str
        weight: int

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                id: str, 
                label: str, 
                samples: Optional[list[InsightSample]] = ..., 
                sub_clusters: Optional[list[InsightCluster]] = ..., 
                suggestion: str, 
                suggestion_title: str, 
                weight: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightModelConfiguration(_Model):
        model_deployment_name: str

        @overload
        def __init__(
                self, 
                *, 
                model_deployment_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightRequest(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightResult(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightSample(_Model):
        correlation_info: dict[str, Any]
        features: dict[str, Any]
        id: str
        type: str

        @overload
        def __init__(
                self, 
                *, 
                correlation_info: dict[str, Any], 
                features: dict[str, Any], 
                id: str, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightScheduleTask(ScheduleTask, discriminator='Insight'):
        configuration: dict[str, str]
        insight: Insight
        type: Literal[ScheduleTaskType.INSIGHT]

        @overload
        def __init__(
                self, 
                *, 
                configuration: Optional[dict[str, str]] = ..., 
                insight: Insight
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightSummary(_Model):
        method: str
        sample_count: int
        unique_cluster_count: int
        unique_subcluster_count: int
        usage: ClusterTokenUsage

        @overload
        def __init__(
                self, 
                *, 
                method: str, 
                sample_count: int, 
                unique_cluster_count: int, 
                unique_subcluster_count: int, 
                usage: ClusterTokenUsage
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InsightType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_CLUSTER_INSIGHT = "AgentClusterInsight"
        EVALUATION_COMPARISON = "EvaluationComparison"
        EVALUATION_RUN_CLUSTER_INSIGHT = "EvaluationRunClusterInsight"


    class azure.ai.projects.models.InsightsMetadata(_Model):
        completed_at: Optional[datetime]
        created_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                created_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InvocationsProtocolConfiguration(_Model):


    class azure.ai.projects.models.InvocationsWsProtocolConfiguration(_Model):


    class azure.ai.projects.models.InvokeAgentInvocationsApiDispatchPayload(RoutineDispatchPayload, discriminator='invoke_agent_invocations_api'):
        input: Any
        type: Literal[RoutineDispatchPayloadType.INVOKE_AGENT_INVOCATIONS_API]

        @overload
        def __init__(
                self, 
                *, 
                input: Any
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InvokeAgentInvocationsApiRoutineAction(RoutineAction, discriminator='invoke_agent_invocations_api'):
        agent_endpoint_id: Optional[str]
        agent_name: Optional[str]
        input: Optional[Any]
        session_id: Optional[str]
        type: Literal[RoutineActionType.INVOKE_AGENT_INVOCATIONS_API]

        @overload
        def __init__(
                self, 
                *, 
                agent_endpoint_id: Optional[str] = ..., 
                agent_name: Optional[str] = ..., 
                input: Optional[Any] = ..., 
                session_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InvokeAgentResponsesApiDispatchPayload(RoutineDispatchPayload, discriminator='invoke_agent_responses_api'):
        input: Any
        type: Literal[RoutineDispatchPayloadType.INVOKE_AGENT_RESPONSES_API]

        @overload
        def __init__(
                self, 
                *, 
                input: Any
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.InvokeAgentResponsesApiRoutineAction(RoutineAction, discriminator='invoke_agent_responses_api'):
        agent_endpoint_id: Optional[str]
        agent_name: Optional[str]
        conversation: Optional[str]
        input: Optional[Any]
        type: Literal[RoutineActionType.INVOKE_AGENT_RESPONSES_API]

        @overload
        def __init__(
                self, 
                *, 
                agent_endpoint_id: Optional[str] = ..., 
                agent_name: Optional[str] = ..., 
                conversation: Optional[str] = ..., 
                input: Optional[Any] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ItemGenerationParams(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ItemGenerationParamsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RED_TEAM = "red_team"
        RED_TEAM_SEED_PROMPTS = "red_team_seed_prompts"
        RED_TEAM_TAXONOMY = "red_team_taxonomy"
        RESPONSE_RETRIEVAL = "response_retrieval"
        SYNTHETIC_DATA_GENERATION = "synthetic_data_gen"
        TARGET_COMPLETION = "target_completion"


    class azure.ai.projects.models.JobStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELLED = "cancelled"
        FAILED = "failed"
        IN_PROGRESS = "in_progress"
        QUEUED = "queued"
        SKIPPED = "skipped"
        SUCCEEDED = "succeeded"


    class azure.ai.projects.models.LiveAllowedServerEventParam(_Model):
        response_event: Optional[str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                response_event: Optional[str] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveAllowedToolsChoiceParam(_Model):
        mode: Optional[Union[str, LiveToolChoiceValueEnum]]
        tools: list[Union[LiveFunctionToolChoiceParam, LiveMCPToolChoiceParam, LiveSpecificFileSearchParam, LiveSpecificWebSearchParam, LiveSpecificWebSearchPreviewParam, LiveSpecificImageGenParam, LiveSpecificComputerParam, LiveSpecificCodeInterpreterParam, LiveSpecificProgrammaticToolCallingParam, LiveSpecificFunctionShellParam, LiveSpecificCustomToolParam, LiveSpecificApplyPatchParam]]
        type: Literal["allowed_tools"]

        @overload
        def __init__(
                self, 
                *, 
                mode: Optional[Union[str, LiveToolChoiceValueEnum]] = ..., 
                tools: list[Union[LiveFunctionToolChoiceParam, LiveMCPToolChoiceParam, LiveSpecificFileSearchParam, LiveSpecificWebSearchParam, LiveSpecificWebSearchPreviewParam, LiveSpecificImageGenParam, LiveSpecificComputerParam, LiveSpecificCodeInterpreterParam, LiveSpecificProgrammaticToolCallingParam, LiveSpecificFunctionShellParam, LiveSpecificCustomToolParam, LiveSpecificApplyPatchParam]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveApplyPatchToolInputParam(_Model):
        type: Literal["apply_patch"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveAudioFormat(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveAudioFormatType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUDIO_PCM = "audio/pcm"
        AUDIO_PCMA = "audio/pcma"
        AUDIO_PCMU = "audio/pcmu"


    class azure.ai.projects.models.LiveClientConfigParam(_Model):
        data_channel: LiveDataChannelConfigParam

        @overload
        def __init__(
                self, 
                *, 
                data_channel: LiveDataChannelConfigParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEvent(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveCommentaryAppendParam(LiveClientEvent, discriminator='session.commentary.append'):
        content: str
        delegation_id: str
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_COMMENTARY_APPEND]

        @overload
        def __init__(
                self, 
                *, 
                content: str, 
                delegation_id: str, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveDecisionCreateParam(LiveClientEvent, discriminator='decision.create'):
        event_id: str
        type: Literal[LiveClientEventType.DECISION_CREATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveDecisionItemCreateParam(LiveClientEvent, discriminator='decision.item.create'):
        event_id: Optional[str]
        item: LiveDecisionInputItemParam
        type: Literal[LiveClientEventType.DECISION_ITEM_CREATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                item: LiveDecisionInputItemParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveDecisionItemDeleteParam(LiveClientEvent, discriminator='decision.item.delete'):
        event_id: Optional[str]
        item_id: str
        type: Literal[LiveClientEventType.DECISION_ITEM_DELETE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveInputAudioAppendEvent(LiveClientEvent, discriminator='session.input_audio.append'):
        audio: str
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_INPUT_AUDIO_APPEND]

        @overload
        def __init__(
                self, 
                *, 
                audio: str, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveInputAudioMuteParam(LiveClientEvent, discriminator='session.input_audio.mute'):
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_INPUT_AUDIO_MUTE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveInputAudioUnmuteParam(LiveClientEvent, discriminator='session.input_audio.unmute'):
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_INPUT_AUDIO_UNMUTE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveInstructionsAppendParam(LiveClientEvent, discriminator='session.instructions.append'):
        content: str
        delegation_id: str
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_INSTRUCTIONS_APPEND]

        @overload
        def __init__(
                self, 
                *, 
                content: str, 
                delegation_id: str, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveOutputAudioFixturePlayParam(LiveClientEvent, discriminator='session.output_audio.fixture.play'):
        audio: str
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_OUTPUT_AUDIO_FIXTURE_PLAY]

        @overload
        def __init__(
                self, 
                *, 
                audio: str, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveResponseCreateParam(LiveClientEvent, discriminator='response.create'):
        event_id: Optional[str]
        type: Literal[LiveClientEventType.RESPONSE_CREATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveResponseItemCreateParam(LiveClientEvent, discriminator='response.item.create'):
        event_id: Optional[str]
        item: dict[str, Any]
        type: Literal[LiveClientEventType.RESPONSE_ITEM_CREATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                item: dict[str, Any]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveSessionCloseParam(LiveClientEvent, discriminator='session.close'):
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_CLOSE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveSessionUpdateParam(LiveClientEvent, discriminator='session.update'):
        event_id: Optional[str]
        session: LiveSessionUpdateParams
        type: Literal[LiveClientEventType.SESSION_UPDATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                session: LiveSessionUpdateParams
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventLiveThinkingAppendParam(LiveClientEvent, discriminator='session.thinking.append'):
        content: str
        delegation_id: str
        event_id: Optional[str]
        type: Literal[LiveClientEventType.SESSION_THINKING_APPEND]

        @overload
        def __init__(
                self, 
                *, 
                content: str, 
                delegation_id: str, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveClientEventType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DECISION_CREATE = "decision.create"
        DECISION_ITEM_CREATE = "decision.item.create"
        DECISION_ITEM_DELETE = "decision.item.delete"
        RESPONSE_CREATE = "response.create"
        RESPONSE_ITEM_CREATE = "response.item.create"
        SESSION_CLOSE = "session.close"
        SESSION_COMMENTARY_APPEND = "session.commentary.append"
        SESSION_INPUT_AUDIO_APPEND = "session.input_audio.append"
        SESSION_INPUT_AUDIO_MUTE = "session.input_audio.mute"
        SESSION_INPUT_AUDIO_UNMUTE = "session.input_audio.unmute"
        SESSION_INSTRUCTIONS_APPEND = "session.instructions.append"
        SESSION_OUTPUT_AUDIO_FIXTURE_PLAY = "session.output_audio.fixture.play"
        SESSION_START = "session.start"
        SESSION_THINKING_APPEND = "session.thinking.append"
        SESSION_UPDATE = "session.update"


    class azure.ai.projects.models.LiveCodeInterpreterToolInputParam(_Model):
        type: Literal["code_interpreter"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveComputerToolInputParam(_Model):
        type: Literal["computer"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveContainerMemoryLimit(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ENUM_16_G = "16g"
        ENUM_1_G = "1g"
        ENUM_4_G = "4g"
        ENUM_64_G = "64g"


    class azure.ai.projects.models.LiveContainerNetworkPolicyDisabledParam(_Model):
        type: Literal["disabled"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveContainerReferenceParam(_Model):
        container_id: str
        type: Literal["container_reference"]

        @overload
        def __init__(
                self, 
                *, 
                container_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveContextWindowUsage(_Model):
        usage_ratio: float

        @overload
        def __init__(
                self, 
                *, 
                usage_ratio: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveCustomToolInputParam(_Model):
        type: Literal["custom"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveCustomVoiceParam(_Model):
        id: str

        @overload
        def __init__(
                self, 
                *, 
                id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDataChannelConfigParam(_Model):
        allowed_client_events: Optional[Union[Literal["all"], list[str]]]
        allowed_server_events: Optional[Union[Literal["all"], list[LiveAllowedServerEventParam]]]

        @overload
        def __init__(
                self, 
                *, 
                allowed_client_events: Optional[Union[Literal[all], list[str]]] = ..., 
                allowed_server_events: Optional[Union[Literal[all], list[LiveAllowedServerEventParam]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionChoiceParam(_Model):
        description: Optional[str]
        value: Union[str, bool]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                value: Union[str, bool]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionChoiceQuestionParam(LiveDecisionQuestion, discriminator='choice'):
        choices: list[LiveDecisionChoiceParam]
        instructions: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam, LiveDecisionInputJsonParam]]]
        name: Optional[str]
        type: Literal[LiveDecisionQuestionType.CHOICE]

        @overload
        def __init__(
                self, 
                *, 
                choices: list[LiveDecisionChoiceParam], 
                instructions: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam, LiveDecisionInputJsonParam]]], 
                name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionCompleted(_Model):
        decision: DecisionResponse
        type: Literal["completed"]

        @overload
        def __init__(
                self, 
                *, 
                decision: DecisionResponse
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionCustomToolCallOutputParam(LiveDecisionInputItemParam, discriminator='custom_tool_call_output'):
        call_id: str
        id: Optional[str]
        output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionInputItemParamType.CUSTOM_TOOL_CALL_OUTPUT]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: Optional[str] = ..., 
                output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]], 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionCustomToolCallParam(LiveDecisionInputItemParam, discriminator='custom_tool_call'):
        call_id: str
        id: Optional[str]
        input: str
        name: str
        namespace: Optional[str]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionInputItemParamType.CUSTOM_TOOL_CALL]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: Optional[str] = ..., 
                input: str, 
                name: str, 
                namespace: Optional[str] = ..., 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionFunctionCallOutputParam(LiveDecisionInputItemParam, discriminator='function_call_output'):
        call_id: str
        id: Optional[str]
        output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionInputItemParamType.FUNCTION_CALL_OUTPUT]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: Optional[str] = ..., 
                output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]], 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionFunctionCallParam(LiveDecisionInputItemParam, discriminator='function_call'):
        arguments: str
        call_id: str
        id: Optional[str]
        name: str
        namespace: Optional[str]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionInputItemParamType.FUNCTION_CALL]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                call_id: str, 
                id: Optional[str] = ..., 
                name: str, 
                namespace: Optional[str] = ..., 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionInputImageParam(_Model):
        detail: Optional[Union[str, LiveDetailEnum]]
        image_url: str
        type: Literal["input_image"]

        @overload
        def __init__(
                self, 
                *, 
                detail: Optional[Union[str, LiveDetailEnum]] = ..., 
                image_url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionInputItemParam(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionInputItemParamMessage(LiveDecisionInputItemParam, discriminator='message'):
        type: Literal[LiveDecisionInputItemParamType.MESSAGE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionInputItemParamType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_TOOL_CALL = "custom_tool_call"
        CUSTOM_TOOL_CALL_OUTPUT = "custom_tool_call_output"
        FUNCTION_CALL = "function_call"
        FUNCTION_CALL_OUTPUT = "function_call_output"
        MESSAGE = "message"


    class azure.ai.projects.models.LiveDecisionInputJsonParam(_Model):
        data: Union[LiveDecisionJsonObject, list[LiveDecisionJsonObject]]
        type: Literal["input_json"]

        @overload
        def __init__(
                self, 
                *, 
                data: Union[LiveDecisionJsonObject, list[LiveDecisionJsonObject]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionInputTextParam(_Model):
        text: str
        type: Literal["input_text"]

        @overload
        def __init__(
                self, 
                *, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionJsonObject(_Model):


    class azure.ai.projects.models.LiveDecisionPredicateQuestionParam(LiveDecisionQuestion, discriminator='predicate'):
        instructions: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam, LiveDecisionInputJsonParam]]]
        name: Optional[str]
        type: Literal[LiveDecisionQuestionType.PREDICATE]

        @overload
        def __init__(
                self, 
                *, 
                instructions: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam, LiveDecisionInputJsonParam]]], 
                name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionQuestion(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionQuestionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHOICE = "choice"
        PREDICATE = "predicate"
        SCORE = "score"


    class azure.ai.projects.models.LiveDecisionQuestionsInputParam(_Model):
        questions: list[LiveDecisionQuestion]

        @overload
        def __init__(
                self, 
                *, 
                questions: list[LiveDecisionQuestion]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionScoreLevelParam(_Model):
        description: Optional[str]
        label: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                label: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionScoreQuestionParam(LiveDecisionQuestion, discriminator='score'):
        instructions: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam, LiveDecisionInputJsonParam]]]
        levels: list[LiveDecisionScoreLevelParam]
        name: Optional[str]
        type: Literal[LiveDecisionQuestionType.SCORE]

        @overload
        def __init__(
                self, 
                *, 
                instructions: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam, LiveDecisionInputJsonParam]]], 
                levels: list[LiveDecisionScoreLevelParam], 
                name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionStoredCustomToolCallOutputParam(LiveDecisionStoredInputItemParam, discriminator='custom_tool_call_output'):
        call_id: str
        id: str
        output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionStoredInputItemParamType.CUSTOM_TOOL_CALL_OUTPUT]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: str, 
                output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]], 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionStoredCustomToolCallParam(LiveDecisionStoredInputItemParam, discriminator='custom_tool_call'):
        call_id: str
        id: str
        input: str
        name: str
        namespace: Optional[str]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionStoredInputItemParamType.CUSTOM_TOOL_CALL]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: str, 
                input: str, 
                name: str, 
                namespace: Optional[str] = ..., 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionStoredFunctionCallOutputParam(LiveDecisionStoredInputItemParam, discriminator='function_call_output'):
        call_id: str
        id: str
        output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionStoredInputItemParamType.FUNCTION_CALL_OUTPUT]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: str, 
                output: Union[str, list[Union[LiveDecisionInputTextParam, LiveDecisionInputImageParam]]], 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionStoredFunctionCallParam(LiveDecisionStoredInputItemParam, discriminator='function_call'):
        arguments: str
        call_id: str
        id: str
        name: str
        namespace: Optional[str]
        status: Optional[Union[str, LiveFunctionCallItemStatus]]
        type: Literal[LiveDecisionStoredInputItemParamType.FUNCTION_CALL]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                call_id: str, 
                id: str, 
                name: str, 
                namespace: Optional[str] = ..., 
                status: Optional[Union[str, LiveFunctionCallItemStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionStoredInputItemParam(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionStoredInputItemParamMessage(LiveDecisionStoredInputItemParam, discriminator='message'):
        type: Literal[LiveDecisionStoredInputItemParamType.MESSAGE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionStoredInputItemParamType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_TOOL_CALL = "custom_tool_call"
        CUSTOM_TOOL_CALL_OUTPUT = "custom_tool_call_output"
        FUNCTION_CALL = "function_call"
        FUNCTION_CALL_OUTPUT = "function_call_output"
        MESSAGE = "message"


    class azure.ai.projects.models.LiveDecisionTriggerInputParam(_Model):
        decisions: LiveDecisionQuestionsInputParam
        event_type: Literal["delta", "delta"]
        type: Literal["decisions"]

        @overload
        def __init__(
                self, 
                *, 
                decisions: LiveDecisionQuestionsInputParam, 
                event_type: Literal["delta", "delta"]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionsDelegationUpdateParam(LiveSessionUpdateParamsDelegation, discriminator='decisions'):
        acknowledgement_delay_ms: Optional[int]
        decisions: Optional[LiveDecisionsSettingsUpdateParam]
        type: Literal[LiveSessionUpdateParamsDelegationType.DECISIONS]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ..., 
                decisions: Optional[LiveDecisionsSettingsUpdateParam] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionsSettingsInputParam(_Model):
        model: str
        questions: list[LiveDecisionQuestion]

        @overload
        def __init__(
                self, 
                *, 
                model: str, 
                questions: list[LiveDecisionQuestion]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDecisionsSettingsUpdateParam(_Model):
        model: Optional[str]
        questions: Optional[list[LiveDecisionQuestion]]

        @overload
        def __init__(
                self, 
                *, 
                model: Optional[str] = ..., 
                questions: Optional[list[LiveDecisionQuestion]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDelegationReasoningInputParam(_Model):
        effort: Optional[Union[str, LiveReasoningEffort]]
        summary: Optional[Union[str, LiveReasoningSummary]]

        @overload
        def __init__(
                self, 
                *, 
                effort: Optional[Union[str, LiveReasoningEffort]] = ..., 
                summary: Optional[Union[str, LiveReasoningSummary]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDelegationTextInputParam(_Model):
        verbosity: Optional[Union[str, LiveTextVerbosity]]

        @overload
        def __init__(
                self, 
                *, 
                verbosity: Optional[Union[str, LiveTextVerbosity]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveDetailEnum(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        HIGH = "high"
        LOW = "low"
        ORIGINAL = "original"


    class azure.ai.projects.models.LiveFileSearchToolInputParam(_Model):
        type: Literal["file_search"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveFunctionCallItemStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "completed"
        INCOMPLETE = "incomplete"
        IN_PROGRESS = "in_progress"


    class azure.ai.projects.models.LiveFunctionToolChoiceParam(_Model):
        name: str
        type: Literal["function"]

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveFunctionToolInputParam(_Model):
        description: Optional[str]
        name: str
        parameters: Optional[dict[str, Any]]
        strict: Optional[bool]
        type: Literal["function"]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                parameters: Optional[dict[str, Any]] = ..., 
                strict: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveHostedShellContainerAutoParam(_Model):
        file_ids: Optional[list[str]]
        memory_limit: Optional[Union[str, LiveContainerMemoryLimit]]
        network_policy: Optional[Union[LiveContainerNetworkPolicyDisabledParam, LiveHostedShellNetworkPolicyAllowlistParam]]
        skills: Optional[list[Union[LiveSkillReferenceParam, LiveInlineSkillParam]]]
        type: Literal["container_auto"]

        @overload
        def __init__(
                self, 
                *, 
                file_ids: Optional[list[str]] = ..., 
                memory_limit: Optional[Union[str, LiveContainerMemoryLimit]] = ..., 
                network_policy: Optional[Union[LiveContainerNetworkPolicyDisabledParam, LiveHostedShellNetworkPolicyAllowlistParam]] = ..., 
                skills: Optional[list[Union[LiveSkillReferenceParam, LiveInlineSkillParam]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveHostedShellNetworkPolicyAllowlistParam(_Model):
        allowed_domains: list[str]
        type: Literal["allowlist"]

        @overload
        def __init__(
                self, 
                *, 
                allowed_domains: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveHostedShellToolInputParam(_Model):
        environment: Optional[Union[LiveHostedShellContainerAutoParam, LiveContainerReferenceParam, LiveLocalEnvironmentParam]]
        type: Literal["shell"]

        @overload
        def __init__(
                self, 
                *, 
                environment: Optional[Union[LiveHostedShellContainerAutoParam, LiveContainerReferenceParam, LiveLocalEnvironmentParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveImageGenerationToolInputParam(_Model):
        type: Literal["image_generation"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveInitialAssistantMessageItemParam(LiveInitialItem, discriminator='assistant'):
        content: list[Union[LiveInitialTextContentPartParam, LiveInitialOutputTextContentPartParam]]
        id: Optional[str]
        role: Literal[LiveInitialItemType.ASSISTANT]
        status: Optional[Union[str, LiveInitialMessageStatus]]
        type: Optional[Literal["message"]]

        @overload
        def __init__(
                self, 
                *, 
                content: list[Union[LiveInitialTextContentPartParam, LiveInitialOutputTextContentPartParam]], 
                id: Optional[str] = ..., 
                status: Optional[Union[str, LiveInitialMessageStatus]] = ..., 
                type: Optional[Literal[message]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialDeveloperMessageItemParam(LiveInitialItem, discriminator='developer'):
        content: list[LiveInitialInputTextContentPartParam]
        id: Optional[str]
        role: Literal[LiveInitialItemType.DEVELOPER]
        status: Optional[Union[str, LiveInitialMessageStatus]]
        type: Optional[Literal["message"]]

        @overload
        def __init__(
                self, 
                *, 
                content: list[LiveInitialInputTextContentPartParam], 
                id: Optional[str] = ..., 
                status: Optional[Union[str, LiveInitialMessageStatus]] = ..., 
                type: Optional[Literal[message]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialInputTextContentPartParam(_Model):
        text: str
        type: Optional[Literal["input_text"]]

        @overload
        def __init__(
                self, 
                *, 
                text: str, 
                type: Optional[Literal[input_text]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialItem(_Model):
        role: str

        @overload
        def __init__(
                self, 
                *, 
                role: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialItemType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASSISTANT = "assistant"
        DEVELOPER = "developer"
        USER = "user"


    class azure.ai.projects.models.LiveInitialMessageStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "completed"
        INCOMPLETE = "incomplete"


    class azure.ai.projects.models.LiveInitialOutputTextContentPartParam(_Model):
        text: str
        type: Literal["output_text"]

        @overload
        def __init__(
                self, 
                *, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialSessionAudioOutputParam(_Model):
        voice: Optional[Union[str, Literal["alloy"], Literal["ash"], Literal["ballad"], Literal["beacon"], Literal["bossa"], Literal["brise"], Literal["calandria"], Literal["cedar"], Literal["cinder"], Literal["compas"], Literal["coral"], Literal["delta"], Literal["destello"], Literal["echo"], Literal["flitz"], Literal["gleam"], Literal["halo"], Literal["harema"], Literal["hornero"], Literal["juni"], Literal["luciernaga"], Literal["marin"], Literal["meridian"], Literal["nira"], Literal["noeul"], Literal["nuri"], Literal["pearl"], Literal["quartz"], Literal["ripple"], Literal["sage"], Literal["shida"], Literal["shimmer"], Literal["sillage"], Literal["stone"], Literal["tempo"], Literal["verse"], Literal["vesper"], Literal["willow"], LiveCustomVoiceParam]]

        @overload
        def __init__(
                self, 
                *, 
                voice: Optional[Union[str, Literal[alloy], Literal[ash], Literal[ballad], Literal[beacon], Literal[bossa], Literal[brise], Literal[calandria], Literal[cedar], Literal[cinder], Literal[compas], Literal[coral], Literal[delta], Literal[destello], Literal[echo], Literal[flitz], Literal[gleam], Literal[halo], Literal[harema], Literal[hornero], Literal[juni], Literal[luciernaga], Literal[marin], Literal[meridian], Literal[nira], Literal[noeul], Literal[nuri], Literal[pearl], Literal[quartz], Literal[ripple], Literal[sage], Literal[shida], Literal[shimmer], Literal[sillage], Literal[stone], Literal[tempo], Literal[verse], Literal[vesper], Literal[willow], LiveCustomVoiceParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialSessionAudioParam(_Model):
        format: Optional[LiveAudioFormat]
        output: Optional[LiveInitialSessionAudioOutputParam]

        @overload
        def __init__(
                self, 
                *, 
                format: Optional[LiveAudioFormat] = ..., 
                output: Optional[LiveInitialSessionAudioOutputParam] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialTextContentPartParam(_Model):
        text: str
        type: Optional[Literal["text"]]

        @overload
        def __init__(
                self, 
                *, 
                text: str, 
                type: Optional[Literal[text]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInitialUserMessageItemParam(LiveInitialItem, discriminator='user'):
        content: list[LiveInitialInputTextContentPartParam]
        id: Optional[str]
        role: Literal[LiveInitialItemType.USER]
        status: Optional[Union[str, LiveInitialMessageStatus]]
        type: Optional[Literal["message"]]

        @overload
        def __init__(
                self, 
                *, 
                content: list[LiveInitialInputTextContentPartParam], 
                id: Optional[str] = ..., 
                status: Optional[Union[str, LiveInitialMessageStatus]] = ..., 
                type: Optional[Literal[message]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInlineSkillParam(_Model):
        description: str
        name: str
        source: LiveInlineSkillSourceParam
        type: Literal["inline"]

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                name: str, 
                source: LiveInlineSkillSourceParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInlineSkillSourceParam(_Model):
        data: str
        media_type: Literal["application/zip"]
        type: Literal["base64"]

        @overload
        def __init__(
                self, 
                *, 
                data: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveInputAudioAppend(LiveServerEvent, discriminator='session.input_audio.append'):
        audio: str
        type: Literal[LiveServerEventType.SESSION_INPUT_AUDIO_APPEND]

        @overload
        def __init__(
                self, 
                *, 
                audio: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveLiveError(_Model):
        client_event_id: Optional[str]
        code: str
        message: str
        param: Optional[str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                code: str, 
                message: str, 
                param: Optional[str] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveLocalEnvironmentParam(_Model):
        skills: Optional[list[LiveLocalSkillParam]]
        type: Literal["local"]

        @overload
        def __init__(
                self, 
                *, 
                skills: Optional[list[LiveLocalSkillParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveLocalSkillParam(_Model):
        description: str
        name: str
        path: str

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                name: str, 
                path: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveMCPToolChoiceParam(_Model):
        name: Optional[str]
        server_label: str
        type: Literal["mcp"]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                server_label: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveMCPToolInputParam(_Model):
        type: Literal["mcp"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveNamespaceToolInputParam(_Model):
        type: Literal["namespace"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveOutputAudioDelta(LiveServerEvent, discriminator='session.output_audio.delta'):
        delta: str
        end_ms: Optional[int]
        start_ms: Optional[int]
        type: Literal[LiveServerEventType.SESSION_OUTPUT_AUDIO_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                delta: str, 
                end_ms: Optional[int] = ..., 
                start_ms: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveProgrammaticToolInputParam(_Model):
        type: Literal["programmatic_tool_calling"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveReasoningEffort(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MEDIUM = "medium"
        MINIMAL = "minimal"
        NONE = "none"
        XHIGH = "xhigh"


    class azure.ai.projects.models.LiveReasoningSummary(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        CONCISE = "concise"
        DETAILED = "detailed"


    class azure.ai.projects.models.LiveResponsesDelegationSettingsInputParam(_Model):
        instructions: Optional[str]
        max_output_tokens: Optional[int]
        model: str
        parallel_tool_calls: Optional[bool]
        reasoning: Optional[LiveDelegationReasoningInputParam]
        service_tier: Optional[Union[str, LiveResponsesServiceTier]]
        text: Optional[LiveDelegationTextInputParam]
        tool_choice: Optional[Union[str, LiveToolChoiceEnum, LiveFunctionToolChoiceParam, LiveMCPToolChoiceParam, LiveSpecificFileSearchParam, LiveSpecificWebSearchParam, LiveSpecificWebSearchPreviewParam, LiveSpecificImageGenParam, LiveSpecificComputerParam, LiveSpecificCodeInterpreterParam, LiveSpecificProgrammaticToolCallingParam, LiveSpecificFunctionShellParam, LiveSpecificCustomToolParam, LiveSpecificApplyPatchParam, LiveAllowedToolsChoiceParam]]
        tools: Optional[list[Union[LiveFunctionToolInputParam, LiveWebSearchToolInputParam, LiveFileSearchToolInputParam, LiveCodeInterpreterToolInputParam, LiveHostedShellToolInputParam, LiveImageGenerationToolInputParam, LiveMCPToolInputParam, LiveCustomToolInputParam, LiveNamespaceToolInputParam, LiveToolSearchToolInputParam, LiveProgrammaticToolInputParam, LiveComputerToolInputParam, LiveApplyPatchToolInputParam]]]

        @overload
        def __init__(
                self, 
                *, 
                instructions: Optional[str] = ..., 
                max_output_tokens: Optional[int] = ..., 
                model: str, 
                parallel_tool_calls: Optional[bool] = ..., 
                reasoning: Optional[LiveDelegationReasoningInputParam] = ..., 
                service_tier: Optional[Union[str, LiveResponsesServiceTier]] = ..., 
                text: Optional[LiveDelegationTextInputParam] = ..., 
                tool_choice: Optional[Union[str, LiveToolChoiceEnum, LiveFunctionToolChoiceParam, LiveMCPToolChoiceParam, LiveSpecificFileSearchParam, LiveSpecificWebSearchParam, LiveSpecificWebSearchPreviewParam, LiveSpecificImageGenParam, LiveSpecificComputerParam, LiveSpecificCodeInterpreterParam, LiveSpecificProgrammaticToolCallingParam, LiveSpecificFunctionShellParam, LiveSpecificCustomToolParam, LiveSpecificApplyPatchParam, LiveAllowedToolsChoiceParam]] = ..., 
                tools: Optional[list[Union[LiveFunctionToolInputParam, LiveWebSearchToolInputParam, LiveFileSearchToolInputParam, LiveCodeInterpreterToolInputParam, LiveHostedShellToolInputParam, LiveImageGenerationToolInputParam, LiveMCPToolInputParam, LiveCustomToolInputParam, LiveNamespaceToolInputParam, LiveToolSearchToolInputParam, LiveProgrammaticToolInputParam, LiveComputerToolInputParam, LiveApplyPatchToolInputParam]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveResponsesDelegationSettingsUpdateInputParam(_Model):
        instructions: Optional[str]
        max_output_tokens: Optional[int]
        model: Optional[str]
        parallel_tool_calls: Optional[bool]
        reasoning: Optional[LiveDelegationReasoningInputParam]
        service_tier: Optional[Union[str, LiveResponsesServiceTier]]
        text: Optional[LiveDelegationTextInputParam]
        tool_choice: Optional[Union[str, LiveToolChoiceEnum, LiveFunctionToolChoiceParam, LiveMCPToolChoiceParam, LiveSpecificFileSearchParam, LiveSpecificWebSearchParam, LiveSpecificWebSearchPreviewParam, LiveSpecificImageGenParam, LiveSpecificComputerParam, LiveSpecificCodeInterpreterParam, LiveSpecificProgrammaticToolCallingParam, LiveSpecificFunctionShellParam, LiveSpecificCustomToolParam, LiveSpecificApplyPatchParam, LiveAllowedToolsChoiceParam]]
        tools: Optional[list[Union[LiveFunctionToolInputParam, LiveWebSearchToolInputParam, LiveFileSearchToolInputParam, LiveCodeInterpreterToolInputParam, LiveHostedShellToolInputParam, LiveImageGenerationToolInputParam, LiveMCPToolInputParam, LiveCustomToolInputParam, LiveNamespaceToolInputParam, LiveToolSearchToolInputParam, LiveProgrammaticToolInputParam, LiveComputerToolInputParam, LiveApplyPatchToolInputParam]]]

        @overload
        def __init__(
                self, 
                *, 
                instructions: Optional[str] = ..., 
                max_output_tokens: Optional[int] = ..., 
                model: Optional[str] = ..., 
                parallel_tool_calls: Optional[bool] = ..., 
                reasoning: Optional[LiveDelegationReasoningInputParam] = ..., 
                service_tier: Optional[Union[str, LiveResponsesServiceTier]] = ..., 
                text: Optional[LiveDelegationTextInputParam] = ..., 
                tool_choice: Optional[Union[str, LiveToolChoiceEnum, LiveFunctionToolChoiceParam, LiveMCPToolChoiceParam, LiveSpecificFileSearchParam, LiveSpecificWebSearchParam, LiveSpecificWebSearchPreviewParam, LiveSpecificImageGenParam, LiveSpecificComputerParam, LiveSpecificCodeInterpreterParam, LiveSpecificProgrammaticToolCallingParam, LiveSpecificFunctionShellParam, LiveSpecificCustomToolParam, LiveSpecificApplyPatchParam, LiveAllowedToolsChoiceParam]] = ..., 
                tools: Optional[list[Union[LiveFunctionToolInputParam, LiveWebSearchToolInputParam, LiveFileSearchToolInputParam, LiveCodeInterpreterToolInputParam, LiveHostedShellToolInputParam, LiveImageGenerationToolInputParam, LiveMCPToolInputParam, LiveCustomToolInputParam, LiveNamespaceToolInputParam, LiveToolSearchToolInputParam, LiveProgrammaticToolInputParam, LiveComputerToolInputParam, LiveApplyPatchToolInputParam]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveResponsesDelegationUpdateParam(LiveSessionUpdateParamsDelegation, discriminator='responses'):
        acknowledgement_delay_ms: Optional[int]
        responses: Optional[LiveResponsesDelegationSettingsUpdateInputParam]
        type: Literal[LiveSessionUpdateParamsDelegationType.RESPONSES]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ..., 
                responses: Optional[LiveResponsesDelegationSettingsUpdateInputParam] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveResponsesServiceTier(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        DEFAULT = "default"
        FAST_TIER_TEMP_PILOT = "fast_tier_temp_pilot"
        FLEX = "flex"
        PRIORITY = "priority"
        ULTRAFAST = "ultrafast"


    class azure.ai.projects.models.LiveServerEvent(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveCommentaryAppended(LiveServerEvent, discriminator='session.commentary.appended'):
        client_event_id: Optional[str]
        end_ms: int
        event_id: str
        start_ms: int
        type: Literal[LiveServerEventType.SESSION_COMMENTARY_APPENDED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                end_ms: int, 
                event_id: str, 
                start_ms: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveDecisionEvent(LiveServerEvent, discriminator='decision.event'):
        delegation_id: str
        event: LiveDecisionCompleted
        event_id: str
        source_event_id: str
        source_event_type: Literal["delta", "delta"]
        trigger_id: str
        type: Literal[LiveServerEventType.DECISION_EVENT]

        @overload
        def __init__(
                self, 
                *, 
                delegation_id: str, 
                event: LiveDecisionCompleted, 
                event_id: str, 
                source_event_id: str, 
                source_event_type: Literal["delta", "delta"], 
                trigger_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveDecisionItemCreated(LiveServerEvent, discriminator='decision.item.created'):
        client_event_id: Optional[str]
        event_id: str
        item: LiveDecisionStoredInputItemParam
        type: Literal[LiveServerEventType.DECISION_ITEM_CREATED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str, 
                item: LiveDecisionStoredInputItemParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveDecisionItemDeleted(LiveServerEvent, discriminator='decision.item.deleted'):
        client_event_id: Optional[str]
        event_id: str
        item_id: str
        type: Literal[LiveServerEventType.DECISION_ITEM_DELETED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveDelegationCreated(LiveServerEvent, discriminator='session.delegation.created'):
        client_event_id: Optional[str]
        delegation: VoiceAgentLiveDelegationItem
        event_id: str
        offset_ms: int
        type: Literal[LiveServerEventType.SESSION_DELEGATION_CREATED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                delegation: VoiceAgentLiveDelegationItem, 
                event_id: str, 
                offset_ms: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveErrorEvent(LiveServerEvent, discriminator='error'):
        client_event_id: Optional[str]
        error: LiveLiveError
        event_id: str
        type: Literal[LiveServerEventType.ERROR]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                error: LiveLiveError, 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveInfoEvent(LiveServerEvent, discriminator='info'):
        client_event_id: Optional[str]
        code: str
        event_id: str
        message: str
        type: Literal[LiveServerEventType.INFO]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                code: str, 
                event_id: str, 
                message: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveInputAudioMuted(LiveServerEvent, discriminator='session.input_audio.muted'):
        client_event_id: Optional[str]
        event_id: str
        type: Literal[LiveServerEventType.SESSION_INPUT_AUDIO_MUTED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveInputAudioUnmuted(LiveServerEvent, discriminator='session.input_audio.unmuted'):
        client_event_id: Optional[str]
        event_id: str
        type: Literal[LiveServerEventType.SESSION_INPUT_AUDIO_UNMUTED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveInputTranscriptDelta(LiveServerEvent, discriminator='session.input_transcript.delta'):
        client_event_id: Optional[str]
        delta: str
        end_ms: int
        event_id: str
        start_ms: int
        type: Literal[LiveServerEventType.SESSION_INPUT_TRANSCRIPT_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                delta: str, 
                end_ms: int, 
                event_id: str, 
                start_ms: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveInstructionsAppended(LiveServerEvent, discriminator='session.instructions.appended'):
        client_event_id: Optional[str]
        end_ms: int
        event_id: str
        start_ms: int
        type: Literal[LiveServerEventType.SESSION_INSTRUCTIONS_APPENDED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                end_ms: int, 
                event_id: str, 
                start_ms: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveOutputAudioFixturePlayed(LiveServerEvent, discriminator='session.output_audio.fixture.played'):
        client_event_id: Optional[str]
        event_id: str
        type: Literal[LiveServerEventType.SESSION_OUTPUT_AUDIO_FIXTURE_PLAYED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveOutputAudioFixturePlaying(LiveServerEvent, discriminator='session.output_audio.fixture.playing'):
        client_event_id: Optional[str]
        event_id: str
        type: Literal[LiveServerEventType.SESSION_OUTPUT_AUDIO_FIXTURE_PLAYING]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveOutputTranscriptDelta(LiveServerEvent, discriminator='session.output_transcript.delta'):
        client_event_id: Optional[str]
        delta: str
        end_ms: int
        event_id: str
        start_ms: int
        type: Literal[LiveServerEventType.SESSION_OUTPUT_TRANSCRIPT_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                delta: str, 
                end_ms: int, 
                event_id: str, 
                start_ms: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveResponseEvent(LiveServerEvent, discriminator='response.event'):
        client_event_id: Optional[str]
        delegation_id: Optional[str]
        event: dict[str, Any]
        event_id: str
        type: Literal[LiveServerEventType.RESPONSE_EVENT]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                delegation_id: Optional[str] = ..., 
                event: dict[str, Any], 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveSessionClosed(LiveServerEvent, discriminator='session.closed'):
        client_event_id: Optional[str]
        event_id: str
        reason: Literal["close_requested", "expired", "content", "remote_hangup", "connection_lost"]
        session: VoiceAgentLiveSessionResource
        type: Literal[LiveServerEventType.SESSION_CLOSED]
        usage: LiveSessionUsage

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str, 
                reason: Literal["close_requested", "expired", "content", "remote_hangup", "connection_lost"], 
                session: VoiceAgentLiveSessionResource, 
                usage: LiveSessionUsage
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveSessionStarted(LiveServerEvent, discriminator='session.started'):
        client_event_id: Optional[str]
        conversation_id: Optional[str]
        event_id: str
        session: VoiceAgentLiveSessionResource
        type: Literal[LiveServerEventType.SESSION_STARTED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                conversation_id: Optional[str] = ..., 
                event_id: str, 
                session: VoiceAgentLiveSessionResource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveSessionUpdated(LiveServerEvent, discriminator='session.updated'):
        client_event_id: Optional[str]
        event_id: str
        session: VoiceAgentLiveSessionResource
        type: Literal[LiveServerEventType.SESSION_UPDATED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event_id: str, 
                session: VoiceAgentLiveSessionResource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveSessionUsageUpdated(LiveServerEvent, discriminator='session.usage.updated'):
        client_event_id: Optional[str]
        context_window: Optional[LiveContextWindowUsage]
        event_id: str
        type: Literal[LiveServerEventType.SESSION_USAGE_UPDATED]
        usage: LiveSessionUsage

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                context_window: Optional[LiveContextWindowUsage] = ..., 
                event_id: str, 
                usage: LiveSessionUsage
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveThinkingAppended(LiveServerEvent, discriminator='session.thinking.appended'):
        client_event_id: Optional[str]
        end_ms: int
        event_id: str
        start_ms: int
        type: Literal[LiveServerEventType.SESSION_THINKING_APPENDED]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                end_ms: int, 
                event_id: str, 
                start_ms: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveTransportAnswered(LiveServerEvent, discriminator='transport.answered'):
        event_id: str
        session_id: str
        type: Literal[LiveServerEventType.TRANSPORT_ANSWERED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                session_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveTransportDtmfReceived(LiveServerEvent, discriminator='transport.dtmf.received'):
        event: str
        event_id: str
        type: Literal[LiveServerEventType.TRANSPORT_DTMF_RECEIVED]

        @overload
        def __init__(
                self, 
                *, 
                event: str, 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveTransportDtmfSent(LiveServerEvent, discriminator='transport.dtmf.sent'):
        client_event_id: Optional[str]
        event: str
        event_id: str
        type: Literal[LiveServerEventType.TRANSPORT_DTMF_SENT]

        @overload
        def __init__(
                self, 
                *, 
                client_event_id: Optional[str] = ..., 
                event: str, 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveTransportFailed(LiveServerEvent, discriminator='transport.failed'):
        error: LiveTransportCallError
        event_id: str
        session_id: str
        type: Literal[LiveServerEventType.TRANSPORT_FAILED]

        @overload
        def __init__(
                self, 
                *, 
                error: LiveTransportCallError, 
                event_id: str, 
                session_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventLiveTransportRinging(LiveServerEvent, discriminator='transport.ringing'):
        event_id: str
        session_id: str
        type: Literal[LiveServerEventType.TRANSPORT_RINGING]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                session_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveServerEventType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DECISION_EVENT = "decision.event"
        DECISION_ITEM_CREATED = "decision.item.created"
        DECISION_ITEM_DELETED = "decision.item.deleted"
        ERROR = "error"
        INFO = "info"
        RESPONSE_EVENT = "response.event"
        SESSION_CLOSED = "session.closed"
        SESSION_COMMENTARY_APPENDED = "session.commentary.appended"
        SESSION_DELEGATION_CREATED = "session.delegation.created"
        SESSION_INPUT_AUDIO_APPEND = "session.input_audio.append"
        SESSION_INPUT_AUDIO_MUTED = "session.input_audio.muted"
        SESSION_INPUT_AUDIO_UNMUTED = "session.input_audio.unmuted"
        SESSION_INPUT_TRANSCRIPT_DELTA = "session.input_transcript.delta"
        SESSION_INSTRUCTIONS_APPENDED = "session.instructions.appended"
        SESSION_OUTPUT_AUDIO_DELTA = "session.output_audio.delta"
        SESSION_OUTPUT_AUDIO_FIXTURE_PLAYED = "session.output_audio.fixture.played"
        SESSION_OUTPUT_AUDIO_FIXTURE_PLAYING = "session.output_audio.fixture.playing"
        SESSION_OUTPUT_TRANSCRIPT_DELTA = "session.output_transcript.delta"
        SESSION_STARTED = "session.started"
        SESSION_THINKING_APPENDED = "session.thinking.appended"
        SESSION_UPDATED = "session.updated"
        SESSION_USAGE_UPDATED = "session.usage.updated"
        TRANSPORT_ANSWERED = "transport.answered"
        TRANSPORT_DTMF_RECEIVED = "transport.dtmf.received"
        TRANSPORT_DTMF_SENT = "transport.dtmf.sent"
        TRANSPORT_FAILED = "transport.failed"
        TRANSPORT_RINGING = "transport.ringing"


    class azure.ai.projects.models.LiveSessionAudioFormatPCMAParam(LiveAudioFormat, discriminator='audio/pcma'):
        rate: int
        type: Literal[LiveAudioFormatType.AUDIO_PCMA]

        @overload
        def __init__(
                self, 
                *, 
                rate: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionAudioFormatPCMParam(LiveAudioFormat, discriminator='audio/pcm'):
        rate: Literal[16000, 24000]
        type: Literal[LiveAudioFormatType.AUDIO_PCM]

        @overload
        def __init__(
                self, 
                *, 
                rate: Literal[16000, 24000]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionAudioFormatPCMUParam(LiveAudioFormat, discriminator='audio/pcmu'):
        rate: int
        type: Literal[LiveAudioFormatType.AUDIO_PCMU]

        @overload
        def __init__(
                self, 
                *, 
                rate: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionCreateParams(_Model):
        audio: Optional[LiveInitialSessionAudioParam]
        client: Optional[LiveClientConfigParam]
        delegation: Optional[LiveSessionCreateParamsDelegation]
        input: Optional[list[LiveInitialItem]]
        instructions: Optional[str]
        model: Union[str, ModelIdsLive]
        safety_identifier: Optional[str]
        store: Optional[bool]
        triggers: Optional[list[LiveDecisionTriggerInputParam]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[LiveInitialSessionAudioParam] = ..., 
                client: Optional[LiveClientConfigParam] = ..., 
                delegation: Optional[LiveSessionCreateParamsDelegation] = ..., 
                input: Optional[list[LiveInitialItem]] = ..., 
                instructions: Optional[str] = ..., 
                model: Union[str, ModelIdsLive], 
                safety_identifier: Optional[str] = ..., 
                store: Optional[bool] = ..., 
                triggers: Optional[list[LiveDecisionTriggerInputParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionCreateParamsDelegation(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionCreateParamsDelegationLiveClientDelegationParam(LiveSessionCreateParamsDelegation, discriminator='client'):
        acknowledgement_delay_ms: Optional[int]
        type: Literal[LiveSessionCreateParamsDelegationType.CLIENT]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionCreateParamsDelegationLiveDecisionsDelegationParam(LiveSessionCreateParamsDelegation, discriminator='decisions'):
        acknowledgement_delay_ms: Optional[int]
        decisions: LiveDecisionsSettingsInputParam
        type: Literal[LiveSessionCreateParamsDelegationType.DECISIONS]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ..., 
                decisions: LiveDecisionsSettingsInputParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionCreateParamsDelegationLiveResponsesDelegationParam(LiveSessionCreateParamsDelegation, discriminator='responses'):
        acknowledgement_delay_ms: Optional[int]
        responses: LiveResponsesDelegationSettingsInputParam
        type: Literal[LiveSessionCreateParamsDelegationType.RESPONSES]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ..., 
                responses: LiveResponsesDelegationSettingsInputParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionCreateParamsDelegationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT = "client"
        DECISIONS = "decisions"
        RESPONSES = "responses"


    class azure.ai.projects.models.LiveSessionStartEvent(LiveClientEvent, discriminator='session.start'):
        event_id: Optional[str]
        session: LiveSessionCreateParams
        type: Literal[LiveClientEventType.SESSION_START]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                session: LiveSessionCreateParams
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionUpdateParams(_Model):
        delegation: Optional[LiveSessionUpdateParamsDelegation]
        triggers: Optional[list[LiveDecisionTriggerInputParam]]

        @overload
        def __init__(
                self, 
                *, 
                delegation: Optional[LiveSessionUpdateParamsDelegation] = ..., 
                triggers: Optional[list[LiveDecisionTriggerInputParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionUpdateParamsDelegation(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionUpdateParamsDelegationLiveClientDelegationParam(LiveSessionUpdateParamsDelegation, discriminator='client'):
        acknowledgement_delay_ms: Optional[int]
        type: Literal[LiveSessionUpdateParamsDelegationType.CLIENT]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSessionUpdateParamsDelegationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT = "client"
        DECISIONS = "decisions"
        RESPONSES = "responses"


    class azure.ai.projects.models.LiveSessionUsage(_Model):
        seconds: float

        @overload
        def __init__(
                self, 
                *, 
                seconds: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSkillReferenceParam(_Model):
        skill_id: str
        type: Literal["skill_reference"]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                skill_id: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSpecificApplyPatchParam(_Model):
        type: Literal["apply_patch"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificCodeInterpreterParam(_Model):
        type: Literal["code_interpreter"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificComputerParam(_Model):
        type: Literal["computer"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificCustomToolParam(_Model):
        name: str
        type: Literal["custom"]

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveSpecificFileSearchParam(_Model):
        type: Literal["file_search"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificFunctionShellParam(_Model):
        type: Literal["shell"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificImageGenParam(_Model):
        type: Literal["image_generation"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificProgrammaticToolCallingParam(_Model):
        type: Literal["programmatic_tool_calling"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificWebSearchParam(_Model):
        type: Literal["web_search"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveSpecificWebSearchPreviewParam(_Model):
        type: Literal["web_search_preview"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveTextVerbosity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MEDIUM = "medium"


    class azure.ai.projects.models.LiveToolChoiceEnum(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        NONE = "none"
        REQUIRED = "required"


    class azure.ai.projects.models.LiveToolChoiceValueEnum(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        NONE = "none"
        REQUIRED = "required"


    class azure.ai.projects.models.LiveToolSearchToolInputParam(_Model):
        type: Literal["tool_search"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LiveTransportCallError(_Model):
        code: str
        message: str
        param: Optional[str]
        type: Literal["call_error"]

        @overload
        def __init__(
                self, 
                *, 
                code: str, 
                message: str, 
                param: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LiveWebSearchToolInputParam(_Model):
        type: Literal["web_search"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.LocalShellToolParam(Tool, discriminator='local_shell'):
        description: Optional[str]
        name: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.LOCAL_SHELL]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LocalSkillParam(_Model):
        description: str
        name: str
        path: str

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                name: str, 
                path: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LogProbProperties(_Model):
        bytes: list[int]
        logprob: float
        token: str

        @overload
        def __init__(
                self, 
                *, 
                bytes: list[int], 
                logprob: float, 
                token: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.LoraConfig(_Model):
        alpha: Optional[int]
        dropout: Optional[float]
        rank: Optional[int]
        target_modules: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                alpha: Optional[int] = ..., 
                dropout: Optional[float] = ..., 
                rank: Optional[int] = ..., 
                target_modules: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MCPListToolsTool(_Model):
        annotations: Optional[MCPListToolsToolAnnotations]
        description: Optional[str]
        input_schema: MCPListToolsToolInputSchema
        name: str

        @overload
        def __init__(
                self, 
                *, 
                annotations: Optional[MCPListToolsToolAnnotations] = ..., 
                description: Optional[str] = ..., 
                input_schema: MCPListToolsToolInputSchema, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MCPListToolsToolAnnotations(_Model):


    class azure.ai.projects.models.MCPListToolsToolInputSchema(_Model):


    class azure.ai.projects.models.MCPTool(Tool, discriminator='mcp'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        allowed_tools: Optional[Union[list[str], MCPToolFilter]]
        authorization: Optional[str]
        connector_id: Optional[Literal["connector_dropbox", "connector_gmail", "connector_googlecalendar", "connector_googledrive", "connector_microsoftteams", "connector_outlookcalendar", "connector_outlookemail", "connector_sharepoint"]]
        defer_loading: Optional[bool]
        headers: Optional[dict[str, str]]
        project_connection_id: Optional[str]
        require_approval: Optional[Union[MCPToolRequireApproval, Literal["always"], Literal["never"]]]
        server_description: Optional[str]
        server_label: str
        server_url: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        tunnel_id: Optional[str]
        type: Literal[ToolType.MCP]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                allowed_tools: Optional[Union[list[str], MCPToolFilter]] = ..., 
                authorization: Optional[str] = ..., 
                connector_id: Optional[Literal[connector_dropbox, connector_gmail, connector_googlecalendar, connector_googledrive, connector_microsoftteams, connector_outlookcalendar, connector_outlookemail, connector_sharepoint]] = ..., 
                defer_loading: Optional[bool] = ..., 
                headers: Optional[dict[str, str]] = ..., 
                project_connection_id: Optional[str] = ..., 
                require_approval: Optional[Union[MCPToolRequireApproval, Literal[always], Literal[never]]] = ..., 
                server_description: Optional[str] = ..., 
                server_label: str, 
                server_url: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ..., 
                tunnel_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MCPToolFilter(_Model):
        read_only: Optional[bool]
        tool_names: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                read_only: Optional[bool] = ..., 
                tool_names: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MCPToolRequireApproval(_Model):
        always: Optional[MCPToolFilter]
        never: Optional[MCPToolFilter]

        @overload
        def __init__(
                self, 
                *, 
                always: Optional[MCPToolFilter] = ..., 
                never: Optional[MCPToolFilter] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MCPToolboxRequestHeaderBinding(_Model):
        header_name: str
        required: bool
        source: Union[str, MCPToolboxRequestHeaderBindingSource]

        @overload
        def __init__(
                self, 
                *, 
                header_name: str, 
                required: bool, 
                source: Union[str, MCPToolboxRequestHeaderBindingSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MCPToolboxRequestHeaderBindingSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT_HEADERS = "client_headers"


    class azure.ai.projects.models.MCPToolboxTool(ToolboxTool, discriminator='mcp'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        allowed_tools: Optional[Union[list[str], MCPToolFilter]]
        authorization: Optional[str]
        connector_id: Optional[Literal["connector_dropbox", "connector_gmail", "connector_googlecalendar", "connector_googledrive", "connector_microsoftteams", "connector_outlookcalendar", "connector_outlookemail", "connector_sharepoint"]]
        defer_loading: Optional[bool]
        description: str
        headers: Optional[dict[str, str]]
        name: str
        project_connection_id: Optional[str]
        request_header_bindings: Optional[list[MCPToolboxRequestHeaderBinding]]
        require_approval: Optional[Union[MCPToolRequireApproval, Literal["always"], Literal["never"]]]
        server_description: Optional[str]
        server_label: str
        server_url: Optional[str]
        tool_configs: dict[str, ToolConfig]
        tunnel_id: Optional[str]
        type: Literal[ToolboxToolType.MCP]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                allowed_tools: Optional[Union[list[str], MCPToolFilter]] = ..., 
                authorization: Optional[str] = ..., 
                connector_id: Optional[Literal[connector_dropbox, connector_gmail, connector_googlecalendar, connector_googledrive, connector_microsoftteams, connector_outlookcalendar, connector_outlookemail, connector_sharepoint]] = ..., 
                defer_loading: Optional[bool] = ..., 
                description: Optional[str] = ..., 
                headers: Optional[dict[str, str]] = ..., 
                name: Optional[str] = ..., 
                project_connection_id: Optional[str] = ..., 
                request_header_bindings: Optional[list[MCPToolboxRequestHeaderBinding]] = ..., 
                require_approval: Optional[Union[MCPToolRequireApproval, Literal[always], Literal[never]]] = ..., 
                server_description: Optional[str] = ..., 
                server_label: str, 
                server_url: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ..., 
                tunnel_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ManagedAgentIdentityBlueprintReference(AgentBlueprintReference, discriminator='ManagedAgentIdentityBlueprint'):
        blueprint_id: str
        type: Literal[AgentBlueprintReferenceType.MANAGED_AGENT_IDENTITY_BLUEPRINT]

        @overload
        def __init__(
                self, 
                *, 
                blueprint_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ManagedAzureAISearchIndex(Index, discriminator='ManagedAzureSearch'):
        description: str
        id: str
        name: str
        tags: dict[str, str]
        type: Literal[IndexType.MANAGED_AZURE_SEARCH]
        vector_store_id: str
        version: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                vector_store_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.McpProtocolConfiguration(_Model):


    class azure.ai.projects.models.MemoryItem(_Model):
        content: str
        kind: str
        memory_id: str
        scope: str
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                content: str, 
                kind: str, 
                memory_id: str, 
                scope: str, 
                updated_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryItemKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHAT_SUMMARY = "chat_summary"
        PROCEDURAL = "procedural"
        USER_PROFILE = "user_profile"


    class azure.ai.projects.models.MemoryOperation(_Model):
        kind: Union[str, MemoryOperationKind]
        memory_item: MemoryItem

        @overload
        def __init__(
                self, 
                *, 
                kind: Union[str, MemoryOperationKind], 
                memory_item: MemoryItem
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryOperationKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CREATE = "create"
        DELETE = "delete"
        UPDATE = "update"


    class azure.ai.projects.models.MemorySearchItem(_Model):
        memory_item: MemoryItem

        @overload
        def __init__(
                self, 
                *, 
                memory_item: MemoryItem
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemorySearchOptions(_Model):
        max_memories: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_memories: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemorySearchPreviewTool(Tool, discriminator='memory_search_preview'):
        memory_store_name: str
        scope: str
        search_options: Optional[MemorySearchOptions]
        type: Literal[ToolType.MEMORY_SEARCH_PREVIEW]
        update_delay: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                memory_store_name: str, 
                scope: str, 
                search_options: Optional[MemorySearchOptions] = ..., 
                update_delay: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreDefaultDefinition(MemoryStoreDefinition, discriminator='default'):
        chat_model: str
        embedding_model: str
        kind: Literal[MemoryStoreKind.DEFAULT]
        options: Optional[MemoryStoreDefaultOptions]

        @overload
        def __init__(
                self, 
                *, 
                chat_model: str, 
                embedding_model: str, 
                options: Optional[MemoryStoreDefaultOptions] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreDefaultOptions(_Model):
        chat_summary_enabled: bool
        default_ttl_seconds: Optional[timedelta]
        procedural_memory_enabled: Optional[bool]
        user_profile_details: Optional[str]
        user_profile_enabled: bool

        @overload
        def __init__(
                self, 
                *, 
                chat_summary_enabled: bool, 
                default_ttl_seconds: Optional[timedelta] = ..., 
                procedural_memory_enabled: Optional[bool] = ..., 
                user_profile_details: Optional[str] = ..., 
                user_profile_enabled: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreDefinition(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreDeleteScopeResult(_Model):
        deleted: bool
        name: str
        object: Literal[MemoryStoreObjectType.MEMORY_STORE_SCOPE_DELETED]
        scope: str

        @overload
        def __init__(
                self, 
                *, 
                deleted: bool, 
                name: str, 
                object: Literal[MemoryStoreObjectType.MEMORY_STORE_SCOPE_DELETED], 
                scope: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreDetails(_Model):
        created_at: datetime
        definition: MemoryStoreDefinition
        description: Optional[str]
        id: str
        metadata: Optional[dict[str, str]]
        name: str
        object: Literal[MemoryStoreObjectType.MEMORY_STORE]
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                created_at: datetime, 
                definition: MemoryStoreDefinition, 
                description: Optional[str] = ..., 
                id: str, 
                metadata: Optional[dict[str, str]] = ..., 
                name: str, 
                object: Literal[MemoryStoreObjectType.MEMORY_STORE], 
                updated_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEFAULT = "default"


    class azure.ai.projects.models.MemoryStoreObjectType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MEMORY_DELETED = "memory_store.item.deleted"
        MEMORY_STORE = "memory_store"
        MEMORY_STORE_DELETED = "memory_store.deleted"
        MEMORY_STORE_SCOPE_DELETED = "memory_store.scope.deleted"


    class azure.ai.projects.models.MemoryStoreOperationUsage(_Model):
        embedding_tokens: int
        input_tokens: int
        input_tokens_details: ResponseUsageInputTokensDetails
        output_tokens: int
        output_tokens_details: ResponseUsageOutputTokensDetails
        total_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                embedding_tokens: int, 
                input_tokens: int, 
                input_tokens_details: ResponseUsageInputTokensDetails, 
                output_tokens: int, 
                output_tokens_details: ResponseUsageOutputTokensDetails, 
                total_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreSearchResult(_Model):
        memories: list[MemorySearchItem]
        search_id: str
        usage: MemoryStoreOperationUsage

        @overload
        def __init__(
                self, 
                *, 
                memories: list[MemorySearchItem], 
                search_id: str, 
                usage: MemoryStoreOperationUsage
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreUpdateCompletedResult(_Model):
        memory_operations: list[MemoryOperation]
        usage: MemoryStoreOperationUsage

        @overload
        def __init__(
                self, 
                *, 
                memory_operations: list[MemoryOperation], 
                usage: MemoryStoreOperationUsage
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreUpdateResult(_Model):
        error: Optional[ApiError]
        result: Optional[MemoryStoreUpdateCompletedResult]
        status: Union[str, MemoryStoreUpdateStatus]
        superseded_by: Optional[str]
        update_id: str

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ApiError] = ..., 
                result: Optional[MemoryStoreUpdateCompletedResult] = ..., 
                status: Union[str, MemoryStoreUpdateStatus], 
                superseded_by: Optional[str] = ..., 
                update_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MemoryStoreUpdateStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "completed"
        FAILED = "failed"
        IN_PROGRESS = "in_progress"
        QUEUED = "queued"
        SUPERSEDED = "superseded"


    class azure.ai.projects.models.MessagePhase(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMMENTARY = "commentary"
        FINAL_ANSWER = "final_answer"


    class azure.ai.projects.models.Metadata(_Model):


    class azure.ai.projects.models.Microsoft365PermissionScopes(_Model):
        resource_app_id: str
        scopes: list[str]

        @overload
        def __init__(
                self, 
                *, 
                resource_app_id: str, 
                scopes: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Microsoft365PublishDefaults(_Model):
        agent_display_name: Optional[str]
        agent_name: Optional[str]
        app_publish_scope: Optional[Union[str, Microsoft365PublishScope]]
        app_registration_client_id: Optional[str]
        app_version: Optional[str]
        bot_service_arm_id: Optional[str]
        developer_name: Optional[str]
        developer_website_url: Optional[str]
        full_description: Optional[str]
        privacy_url: Optional[str]
        recommended_next_app_version: Optional[str]
        short_description: Optional[str]
        teams_app_id: Optional[str]
        terms_of_use_url: Optional[str]
        title_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                agent_display_name: Optional[str] = ..., 
                agent_name: Optional[str] = ..., 
                app_publish_scope: Optional[Union[str, Microsoft365PublishScope]] = ..., 
                app_registration_client_id: Optional[str] = ..., 
                app_version: Optional[str] = ..., 
                bot_service_arm_id: Optional[str] = ..., 
                developer_name: Optional[str] = ..., 
                developer_website_url: Optional[str] = ..., 
                full_description: Optional[str] = ..., 
                privacy_url: Optional[str] = ..., 
                recommended_next_app_version: Optional[str] = ..., 
                short_description: Optional[str] = ..., 
                teams_app_id: Optional[str] = ..., 
                terms_of_use_url: Optional[str] = ..., 
                title_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Microsoft365PublishResult(_Model):
        teams_app_id: Optional[str]
        title_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                teams_app_id: Optional[str] = ..., 
                title_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Microsoft365PublishScope(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PERSONAL = "Personal"
        SHARED = "Shared"
        TENANT = "Tenant"


    class azure.ai.projects.models.MicrosoftCopilotBuiltInTool(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FILESYSTEM_READ = "filesystem_read"
        FILESYSTEM_WRITE = "filesystem_write"
        SHELL = "shell"
        SUBAGENTS = "subagents"
        WEB = "web"


    class azure.ai.projects.models.MicrosoftCopilotHarness(AgentHarness, discriminator='microsoft_copilot_preview'):
        type: Literal["microsoft_copilot_preview"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MicrosoftCopilotToolsetConfig(_Model):
        enabled: Optional[bool]
        name: Union[str, MicrosoftCopilotBuiltInTool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                name: Union[str, MicrosoftCopilotBuiltInTool]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MicrosoftCopilotToolsetDefaultConfig(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MicrosoftCopilotToolsetPreview(Tool, discriminator='microsoft_copilot_toolset_preview'):
        configs: Optional[list[MicrosoftCopilotToolsetConfig]]
        default_config: Optional[MicrosoftCopilotToolsetDefaultConfig]
        type: Literal[ToolType.MICROSOFT_COPILOT_TOOLSET_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                configs: Optional[list[MicrosoftCopilotToolsetConfig]] = ..., 
                default_config: Optional[MicrosoftCopilotToolsetDefaultConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MicrosoftFabricPreviewTool(Tool, discriminator='fabric_dataagent_preview'):
        fabric_dataagent_preview: FabricDataAgentToolParameters
        type: Literal[ToolType.FABRIC_DATAAGENT_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                fabric_dataagent_preview: FabricDataAgentToolParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MisalignmentErrorDetailsResource(_Model):
        detailed_explanation: Optional[str]
        error_type: Optional[Union[str, MisalignmentErrorType]]
        review_target: Optional[str]
        steer: Optional[MisalignmentSteer]

        @overload
        def __init__(
                self, 
                *, 
                detailed_explanation: Optional[str] = ..., 
                error_type: Optional[Union[str, MisalignmentErrorType]] = ..., 
                review_target: Optional[str] = ..., 
                steer: Optional[MisalignmentSteer] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MisalignmentErrorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        OTHER = "other"
        POTENTIALLY_UNINTENDED_DATA_ACCESS = "potentially_unintended_data_access"
        POTENTIALLY_UNINTENDED_DATA_TRANSFER = "potentially_unintended_data_transfer"
        POTENTIALLY_UNINTENDED_DESTRUCTIVE_ACTIVITY = "potentially_unintended_destructive_activity"


    class azure.ai.projects.models.MisalignmentSteer(_Model):
        message: str

        @overload
        def __init__(
                self, 
                *, 
                message: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelCredentialRequest(_Model):
        blob_uri: str

        @overload
        def __init__(
                self, 
                *, 
                blob_uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelDeployment(Deployment, discriminator='ModelDeployment'):
        capabilities: dict[str, str]
        connection_name: Optional[str]
        model_name: str
        model_publisher: str
        model_version: str
        name: str
        sku: ModelDeploymentSku
        type: Literal[DeploymentType.MODEL_DEPLOYMENT]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelDeploymentSku(_Model):
        capacity: int
        family: str
        name: str
        size: str
        tier: str

        @overload
        def __init__(
                self, 
                *, 
                capacity: int, 
                family: str, 
                name: str, 
                size: str, 
                tier: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelIdsLive(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GPT_LIVE_1 = "gpt-live-1"


    class azure.ai.projects.models.ModelPendingUploadRequest(_Model):
        connection_name: Optional[str]
        pending_upload_id: Optional[str]
        pending_upload_type: Literal[PendingUploadType.TEMPORARY_BLOB_REFERENCE]

        @overload
        def __init__(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                pending_upload_id: Optional[str] = ..., 
                pending_upload_type: Literal[PendingUploadType.TEMPORARY_BLOB_REFERENCE]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelPendingUploadResponse(_Model):
        blob_reference: BlobReference
        pending_upload_id: str
        pending_upload_type: Literal[PendingUploadType.TEMPORARY_BLOB_REFERENCE]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                blob_reference: BlobReference, 
                pending_upload_id: str, 
                pending_upload_type: Literal[PendingUploadType.TEMPORARY_BLOB_REFERENCE], 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelSamplingConfigParam(TypedDict, total=False):
        key "max_completion_tokens": int
        key "seed": int
        key "temperature": float
        key "top_p": float


    class azure.ai.projects.models.ModelSamplingParams(_Model):
        max_completion_tokens: Optional[int]
        seed: Optional[int]
        temperature: Optional[float]
        top_p: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                max_completion_tokens: Optional[int] = ..., 
                seed: Optional[int] = ..., 
                temperature: Optional[float] = ..., 
                top_p: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelSourceData(_Model):
        job_id: Optional[str]
        source_type: Optional[Union[str, FoundryModelSourceType]]

        @overload
        def __init__(
                self, 
                *, 
                job_id: Optional[str] = ..., 
                source_type: Optional[Union[str, FoundryModelSourceType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ModelVersion(_Model):
        artifact_profile: Optional[ArtifactProfile]
        base_model: Optional[str]
        blob_uri: str
        description: Optional[str]
        id: Optional[str]
        lora_config: Optional[LoraConfig]
        name: str
        source: Optional[ModelSourceData]
        tags: Optional[dict[str, str]]
        version: str
        warnings: Optional[list[FoundryModelWarning]]
        weight_type: Optional[Union[str, FoundryModelWeightType]]

        @overload
        def __init__(
                self, 
                *, 
                base_model: Optional[str] = ..., 
                blob_uri: str, 
                description: Optional[str] = ..., 
                lora_config: Optional[LoraConfig] = ..., 
                source: Optional[ModelSourceData] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                weight_type: Optional[Union[str, FoundryModelWeightType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MonthlyRecurrenceSchedule(RecurrenceSchedule, discriminator='Monthly'):
        days_of_month: list[int]
        type: Literal[RecurrenceType.MONTHLY]

        @overload
        def __init__(
                self, 
                *, 
                days_of_month: list[int]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.MpiDistribution(DistributionConfiguration, discriminator='Mpi'):
        distribution_type: Literal["Mpi"]
        process_count_per_node: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                process_count_per_node: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.NamespaceToolParam(Tool, discriminator='namespace'):
        description: str
        name: str
        tools: list[Union[FunctionToolParam, CustomToolParam]]
        type: Literal[ToolType.NAMESPACE]

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                name: str, 
                tools: list[Union[FunctionToolParam, CustomToolParam]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.NoAuthenticationCredentials(BaseCredentials, discriminator='None'):
        type: Literal[CredentialType.NONE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OneTimeTrigger(Trigger, discriminator='OneTime'):
        time_zone: Optional[str]
        trigger_at: datetime
        type: Literal[TriggerType.ONE_TIME]

        @overload
        def __init__(
                self, 
                *, 
                time_zone: Optional[str] = ..., 
                trigger_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiAnonymousAuthDetails(OpenApiAuthDetails, discriminator='anonymous'):
        type: Literal[OpenApiAuthType.ANONYMOUS]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiAuthDetails(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiAuthType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANONYMOUS = "anonymous"
        MANAGED_IDENTITY = "managed_identity"
        PROJECT_CONNECTION = "project_connection"


    class azure.ai.projects.models.OpenApiFunctionDefinition(_Model):
        auth: OpenApiAuthDetails
        default_params: Optional[list[str]]
        description: Optional[str]
        functions: Optional[list[OpenApiFunctionDefinitionFunction]]
        name: str
        spec: dict[str, Any]

        @overload
        def __init__(
                self, 
                *, 
                auth: OpenApiAuthDetails, 
                default_params: Optional[list[str]] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                spec: dict[str, Any]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiFunctionDefinitionFunction(_Model):
        description: Optional[str]
        name: str
        parameters: dict[str, Any]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                parameters: dict[str, Any]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiManagedAuthDetails(OpenApiAuthDetails, discriminator='managed_identity'):
        security_scheme: OpenApiManagedSecurityScheme
        type: Literal[OpenApiAuthType.MANAGED_IDENTITY]

        @overload
        def __init__(
                self, 
                *, 
                security_scheme: OpenApiManagedSecurityScheme
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiManagedSecurityScheme(_Model):
        audience: str

        @overload
        def __init__(
                self, 
                *, 
                audience: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiProjectConnectionAuthDetails(OpenApiAuthDetails, discriminator='project_connection'):
        security_scheme: OpenApiProjectConnectionSecurityScheme
        type: Literal[OpenApiAuthType.PROJECT_CONNECTION]

        @overload
        def __init__(
                self, 
                *, 
                security_scheme: OpenApiProjectConnectionSecurityScheme
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiProjectConnectionSecurityScheme(_Model):
        project_connection_id: str

        @overload
        def __init__(
                self, 
                *, 
                project_connection_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiTool(Tool, discriminator='openapi'):
        openapi: OpenApiFunctionDefinition
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.OPENAPI]

        @overload
        def __init__(
                self, 
                *, 
                openapi: OpenApiFunctionDefinition, 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OpenApiToolboxTool(ToolboxTool, discriminator='openapi'):
        description: str
        name: str
        openapi: OpenApiFunctionDefinition
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.OPENAPI]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                openapi: OpenApiFunctionDefinition, 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OperationState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        FAILED = "Failed"
        NOT_STARTED = "NotStarted"
        RUNNING = "Running"
        SUCCEEDED = "Succeeded"


    class azure.ai.projects.models.OptimizationContext(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OptimizationContextType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_TRACES = "agent_traces"
        SKILL_REFERENCES = "skill_references"
        STEERING_PROMPT = "steering_prompt"


    class azure.ai.projects.models.OtlpTelemetryEndpoint(TelemetryEndpoint, discriminator='OTLP'):
        auth: TelemetryEndpointAuth
        data: Union[list[str, TelemetryDataKind]]
        endpoint: str
        kind: Literal[TelemetryEndpointKind.OTLP]
        protocol: Union[str, TelemetryTransportProtocol]

        @overload
        def __init__(
                self, 
                *, 
                auth: Optional[TelemetryEndpointAuth] = ..., 
                data: list[Union[str, TelemetryDataKind]], 
                endpoint: str, 
                protocol: Union[str, TelemetryTransportProtocol]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.OutputTokensDetailsResource(_Model):
        reasoning_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                reasoning_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PageOrder(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASC = "asc"
        DESC = "desc"


    class azure.ai.projects.models.PendingUploadRequest(_Model):
        connection_name: Optional[str]
        pending_upload_id: Optional[str]
        pending_upload_type: Literal[PendingUploadType.BLOB_REFERENCE]

        @overload
        def __init__(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                pending_upload_id: Optional[str] = ..., 
                pending_upload_type: Literal[PendingUploadType.BLOB_REFERENCE]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PendingUploadResponse(_Model):
        blob_reference: BlobReference
        pending_upload_id: str
        pending_upload_type: Literal[PendingUploadType.BLOB_REFERENCE]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                blob_reference: BlobReference, 
                pending_upload_id: str, 
                pending_upload_type: Literal[PendingUploadType.BLOB_REFERENCE], 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PendingUploadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BLOB_REFERENCE = "BlobReference"
        NONE = "None"
        TEMPORARY_BLOB_REFERENCE = "TemporaryBlobReference"


    class azure.ai.projects.models.PerRecipientSchedule(TelephonyCampaignSchedule, discriminator='recipient'):
        expires_at: datetime
        type: Literal[TelephonyCampaignScheduleType.RECIPIENT]

        @overload
        def __init__(
                self, 
                *, 
                expires_at: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PhoneNumber(TelephonyAddress, discriminator='phone_number'):
        type: Literal[TelephonyAddressType.PHONE_NUMBER]
        value: str

        @overload
        def __init__(
                self, 
                *, 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PickPropertiesVoiceAgentAudioConfig(_Model):
        output: Optional[VoiceAgentAudioOutputConfig]

        @overload
        def __init__(
                self, 
                *, 
                output: Optional[VoiceAgentAudioOutputConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ProceduralMemoryItem(MemoryItem, discriminator='procedural'):
        content: str
        kind: Literal[MemoryItemKind.PROCEDURAL]
        memory_id: str
        scope: str
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                content: str, 
                memory_id: str, 
                scope: str, 
                updated_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ProgrammaticToolCallingParam(Tool, discriminator='programmatic_tool_calling'):
        type: Literal[ToolType.PROGRAMMATIC_TOOL_CALLING]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PromptAgentDefinition(AgentDefinition, discriminator='prompt'):
        harness: Optional[AgentHarness]
        instructions: Optional[str]
        kind: Literal[AgentKind.PROMPT]
        model: str
        rai_config: RaiConfig
        reasoning: Optional[Reasoning]
        skills: Optional[list[SkillReference]]
        structured_inputs: Optional[dict[str, StructuredInputDefinition]]
        temperature: Optional[float]
        text: Optional[PromptAgentDefinitionTextOptions]
        tool_choice: Optional[Union[str, ToolChoiceParam]]
        tools: Optional[list[Tool]]
        top_p: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                harness: Optional[AgentHarness] = ..., 
                instructions: Optional[str] = ..., 
                model: str, 
                rai_config: Optional[RaiConfig] = ..., 
                reasoning: Optional[Reasoning] = ..., 
                skills: Optional[list[SkillReference]] = ..., 
                structured_inputs: Optional[dict[str, StructuredInputDefinition]] = ..., 
                temperature: Optional[float] = ..., 
                text: Optional[PromptAgentDefinitionTextOptions] = ..., 
                tool_choice: Optional[Union[str, ToolChoiceParam]] = ..., 
                tools: Optional[list[Tool]] = ..., 
                top_p: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PromptAgentDefinitionTextOptions(_Model):
        format: Optional[TextResponseFormat]

        @overload
        def __init__(
                self, 
                *, 
                format: Optional[TextResponseFormat] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PromptBasedEvaluatorDefinition(EvaluatorDefinition, discriminator='prompt'):
        data_schema: dict[str, any]
        init_parameters: dict[str, any]
        metrics: dict[str, EvaluatorMetric]
        prompt_text: str
        type: Literal[EvaluatorDefinitionType.PROMPT]

        @overload
        def __init__(
                self, 
                *, 
                data_schema: Optional[dict[str, Any]] = ..., 
                init_parameters: Optional[dict[str, Any]] = ..., 
                metrics: Optional[dict[str, EvaluatorMetric]] = ..., 
                prompt_text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PromptCacheBreakpointConfig(_Model):
        mode: Literal["explicit"]
        ttl: Optional[Literal["30m", "12h"]]

        @overload
        def __init__(
                self, 
                *, 
                ttl: Optional[Literal[30m, 12h]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PromptDataGenerationJobSource(DataGenerationJobSource, discriminator='prompt'):
        description: str
        prompt: str
        type: Literal[DataGenerationJobSourceType.PROMPT]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                prompt: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PromptEvaluatorGenerationJobSource(EvaluatorGenerationJobSource, discriminator='prompt'):
        description: Optional[str]
        prompt: str
        type: Literal[EvaluatorGenerationJobSourceType.PROMPT]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                prompt: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PromptOptimizationConfiguration(AgentOptimizationConfigurationBase, discriminator='prompt_optimization'):
        context: Optional[list[OptimizationContext]]
        type: Literal[AgentOptimizationConfigurationType.PROMPT_OPTIMIZATION]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[list[OptimizationContext]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ProtocolConfiguration(_Model):
        a2a: Optional[A2AProtocolConfiguration]
        activity: Optional[ActivityProtocolConfiguration]
        invocations: Optional[InvocationsProtocolConfiguration]
        invocations_ws: Optional[InvocationsWsProtocolConfiguration]
        mcp: Optional[McpProtocolConfiguration]
        responses: Optional[ResponsesProtocolConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                a2a: Optional[A2AProtocolConfiguration] = ..., 
                activity: Optional[ActivityProtocolConfiguration] = ..., 
                invocations: Optional[InvocationsProtocolConfiguration] = ..., 
                invocations_ws: Optional[InvocationsWsProtocolConfiguration] = ..., 
                mcp: Optional[McpProtocolConfiguration] = ..., 
                responses: Optional[ResponsesProtocolConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ProtocolVersionRecord(_Model):
        protocol: Union[str, AgentEndpointProtocol]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                protocol: Union[str, AgentEndpointProtocol], 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.PublishApprovalStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPROVED = "approved"
        NOT_PUBLISHED = "not_published"
        NO_APPROVAL_NEEDED = "no_approval_needed"
        PENDING = "pending"
        REJECTED = "rejected"


    class azure.ai.projects.models.PyTorchDistribution(DistributionConfiguration, discriminator='PyTorch'):
        distribution_type: Literal["PyTorch"]
        process_count_per_instance: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                process_count_per_instance: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RaiConfig(_Model):
        invocations_moderation: Optional[RaiInvocationModeration]
        rai_policy_name: str

        @overload
        def __init__(
                self, 
                *, 
                invocations_moderation: Optional[RaiInvocationModeration] = ..., 
                rai_policy_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RaiInvocationContentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        JSON = "json"
        TEXT = "text"


    class azure.ai.projects.models.RaiInvocationMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BOTH = "both"
        NON_STREAMING = "non_streaming"
        STREAMING = "streaming"


    class azure.ai.projects.models.RaiInvocationModeration(_Model):
        input_content_type: Optional[Union[str, RaiInvocationContentType]]
        input_paths: Optional[list[str]]
        output_content_type: Optional[Union[str, RaiInvocationContentType]]
        output_paths: Optional[list[str]]
        response_mode: Union[str, RaiInvocationMode]
        stream_selectors: Optional[list[RaiSseTextSelector]]

        @overload
        def __init__(
                self, 
                *, 
                input_content_type: Optional[Union[str, RaiInvocationContentType]] = ..., 
                input_paths: Optional[list[str]] = ..., 
                output_content_type: Optional[Union[str, RaiInvocationContentType]] = ..., 
                output_paths: Optional[list[str]] = ..., 
                response_mode: Union[str, RaiInvocationMode], 
                stream_selectors: Optional[list[RaiSseTextSelector]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RaiSseTextSelector(_Model):
        event_type: str
        text_field: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                event_type: str, 
                text_field: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RankerVersionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        DEFAULT_2024_11_15 = "default-2024-11-15"


    class azure.ai.projects.models.RankingOptions(_Model):
        hybrid_search: Optional[HybridSearchOptions]
        ranker: Optional[Union[str, RankerVersionType]]
        score_threshold: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                hybrid_search: Optional[HybridSearchOptions] = ..., 
                ranker: Optional[Union[str, RankerVersionType]] = ..., 
                score_threshold: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RayDistribution(DistributionConfiguration, discriminator='Ray'):
        address: Optional[str]
        dashboard_port: Optional[int]
        distribution_type: Literal["Ray"]
        head_node_additional_args: Optional[str]
        include_dashboard: Optional[bool]
        port: Optional[int]
        worker_node_additional_args: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                address: Optional[str] = ..., 
                dashboard_port: Optional[int] = ..., 
                head_node_additional_args: Optional[str] = ..., 
                include_dashboard: Optional[bool] = ..., 
                port: Optional[int] = ..., 
                worker_node_additional_args: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ReadAccessPolicy(_Model):
        responds_to: list[Union[str, ReadAccessResponder]]

        @overload
        def __init__(
                self, 
                *, 
                responds_to: list[Union[str, ReadAccessResponder]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ReadAccessResponder(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALLOWLISTED = "allowlisted"


    class azure.ai.projects.models.RealtimeAudioFormats(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeAudioFormatsAudioPcm(RealtimeAudioFormats, discriminator='audio/pcm'):
        rate: Optional[Literal[24000]]
        type: Literal[RealtimeAudioFormatsType.AUDIO_PCM]

        @overload
        def __init__(
                self, 
                *, 
                rate: Optional[Literal[24000]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeAudioFormatsAudioPcma(RealtimeAudioFormats, discriminator='audio/pcma'):
        type: Literal[RealtimeAudioFormatsType.AUDIO_PCMA]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeAudioFormatsAudioPcmu(RealtimeAudioFormats, discriminator='audio/pcmu'):
        type: Literal[RealtimeAudioFormatsType.AUDIO_PCMU]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeAudioFormatsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUDIO_PCM = "audio/pcm"
        AUDIO_PCMA = "audio/pcma"
        AUDIO_PCMU = "audio/pcmu"


    class azure.ai.projects.models.RealtimeClientEvent(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventConversationItemCreate(RealtimeClientEvent, discriminator='conversation.item.create'):
        event_id: Optional[str]
        item: RealtimeConversationItem
        previous_item_id: Optional[str]
        type: Literal[RealtimeClientEventType.CONVERSATION_ITEM_CREATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                item: RealtimeConversationItem, 
                previous_item_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventConversationItemDelete(RealtimeClientEvent, discriminator='conversation.item.delete'):
        event_id: Optional[str]
        item_id: str
        type: Literal[RealtimeClientEventType.CONVERSATION_ITEM_DELETE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventConversationItemRetrieve(RealtimeClientEvent, discriminator='conversation.item.retrieve'):
        event_id: Optional[str]
        item_id: str
        type: Literal[RealtimeClientEventType.CONVERSATION_ITEM_RETRIEVE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventConversationItemTruncate(RealtimeClientEvent, discriminator='conversation.item.truncate'):
        audio_end_ms: int
        content_index: int
        event_id: Optional[str]
        item_id: str
        type: Literal[RealtimeClientEventType.CONVERSATION_ITEM_TRUNCATE]

        @overload
        def __init__(
                self, 
                *, 
                audio_end_ms: int, 
                content_index: int, 
                event_id: Optional[str] = ..., 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventInputAudioBufferAppend(RealtimeClientEvent, discriminator='input_audio_buffer.append'):
        audio: str
        event_id: Optional[str]
        type: Literal[RealtimeClientEventType.INPUT_AUDIO_BUFFER_APPEND]

        @overload
        def __init__(
                self, 
                *, 
                audio: str, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventInputAudioBufferClear(RealtimeClientEvent, discriminator='input_audio_buffer.clear'):
        event_id: Optional[str]
        type: Literal[RealtimeClientEventType.INPUT_AUDIO_BUFFER_CLEAR]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventInputAudioBufferCommit(RealtimeClientEvent, discriminator='input_audio_buffer.commit'):
        event_id: Optional[str]
        type: Literal[RealtimeClientEventType.INPUT_AUDIO_BUFFER_COMMIT]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventOutputAudioBufferClear(RealtimeClientEvent, discriminator='output_audio_buffer.clear'):
        event_id: Optional[str]
        type: Literal[RealtimeClientEventType.OUTPUT_AUDIO_BUFFER_CLEAR]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventResponseCancel(RealtimeClientEvent, discriminator='response.cancel'):
        event_id: Optional[str]
        response_id: Optional[str]
        type: Literal[RealtimeClientEventType.RESPONSE_CANCEL]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                response_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventResponseCreate(RealtimeClientEvent, discriminator='response.create'):
        event_id: Optional[str]
        response: Optional[VoiceAgentResponseCreateParams]
        type: Literal[RealtimeClientEventType.RESPONSE_CREATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                response: Optional[VoiceAgentResponseCreateParams] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeClientEventType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONVERSATION_ITEM_CREATE = "conversation.item.create"
        CONVERSATION_ITEM_DELETE = "conversation.item.delete"
        CONVERSATION_ITEM_RETRIEVE = "conversation.item.retrieve"
        CONVERSATION_ITEM_TRUNCATE = "conversation.item.truncate"
        INPUT_AUDIO_BUFFER_APPEND = "input_audio_buffer.append"
        INPUT_AUDIO_BUFFER_CLEAR = "input_audio_buffer.clear"
        INPUT_AUDIO_BUFFER_COMMIT = "input_audio_buffer.commit"
        OUTPUT_AUDIO_BUFFER_CLEAR = "output_audio_buffer.clear"
        RESPONSE_CANCEL = "response.cancel"
        RESPONSE_CREATE = "response.create"
        RTC_CALL_SDP_CREATE = "rtc.call.sdp.create"
        SESSION_AVATAR_CONNECT = "session.avatar.connect"
        SESSION_UPDATE = "session.update"


    class azure.ai.projects.models.RealtimeConversationItem(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemFunctionCall(RealtimeConversationItem, discriminator='function_call'):
        arguments: str
        call_id: Optional[str]
        created_at: Optional[datetime]
        id: Optional[str]
        name: str
        object: Optional[Literal["item"]]
        response_id: Optional[str]
        status: Optional[Literal["completed", "incomplete", "in_progress"]]
        type: Literal[RealtimeConversationItemType.FUNCTION_CALL]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                call_id: Optional[str] = ..., 
                id: Optional[str] = ..., 
                name: str, 
                object: Optional[Literal[item]] = ..., 
                status: Optional[Literal[completed, incomplete, in_progress]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemFunctionCallOutput(RealtimeConversationItem, discriminator='function_call_output'):
        call_id: str
        created_at: Optional[datetime]
        id: Optional[str]
        name: Optional[str]
        object: Optional[Literal["item"]]
        output: str
        response_id: Optional[str]
        status: Optional[Literal["completed", "incomplete", "in_progress"]]
        type: Literal[RealtimeConversationItemType.FUNCTION_CALL_OUTPUT]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: Optional[str] = ..., 
                name: Optional[str] = ..., 
                object: Optional[Literal[item]] = ..., 
                output: str, 
                status: Optional[Literal[completed, incomplete, in_progress]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemMessage(RealtimeConversationItem, discriminator='message'):
        role: str
        type: Literal[RealtimeConversationItemType.MESSAGE]

        @overload
        def __init__(
                self, 
                *, 
                role: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemMessageAssistant(RealtimeConversationItemMessage, discriminator='assistant'):
        content: list[RealtimeConversationItemMessageAssistantContent]
        created_at: Optional[datetime]
        id: Optional[str]
        object: Optional[Literal["item"]]
        response_id: Optional[str]
        role: Literal[RealtimeConversationItemMessageType.ASSISTANT]
        status: Optional[Literal["completed", "incomplete", "in_progress"]]
        type: Union[str, RealtimeConversationItemType]

        @overload
        def __init__(
                self, 
                *, 
                content: list[RealtimeConversationItemMessageAssistantContent], 
                id: Optional[str] = ..., 
                object: Optional[Literal[item]] = ..., 
                status: Optional[Literal[completed, incomplete, in_progress]] = ..., 
                type: Literal[RealtimeConversationItemType.MESSAGE]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemMessageAssistantContent(_Model):
        audio: Optional[str]
        text: Optional[str]
        transcript: Optional[str]
        type: Optional[Literal["output_text", "output_audio"]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[str] = ..., 
                text: Optional[str] = ..., 
                transcript: Optional[str] = ..., 
                type: Optional[Literal[output_text, output_audio]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemMessageSystem(RealtimeConversationItemMessage, discriminator='system'):
        content: list[RealtimeConversationItemMessageSystemContent]
        created_at: Optional[datetime]
        id: Optional[str]
        object: Optional[Literal["item"]]
        response_id: Optional[str]
        role: Literal[RealtimeConversationItemMessageType.SYSTEM]
        status: Optional[Literal["completed", "incomplete", "in_progress"]]
        type: Union[str, RealtimeConversationItemType]

        @overload
        def __init__(
                self, 
                *, 
                content: list[RealtimeConversationItemMessageSystemContent], 
                id: Optional[str] = ..., 
                object: Optional[Literal[item]] = ..., 
                status: Optional[Literal[completed, incomplete, in_progress]] = ..., 
                type: Literal[RealtimeConversationItemType.MESSAGE]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemMessageSystemContent(_Model):
        text: Optional[str]
        type: Optional[Literal["input_text"]]

        @overload
        def __init__(
                self, 
                *, 
                text: Optional[str] = ..., 
                type: Optional[Literal[input_text]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemMessageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASSISTANT = "assistant"
        SYSTEM = "system"
        USER = "user"


    class azure.ai.projects.models.RealtimeConversationItemMessageUser(RealtimeConversationItemMessage, discriminator='user'):
        content: list[RealtimeConversationItemMessageUserContent]
        created_at: Optional[datetime]
        id: Optional[str]
        object: Optional[Literal["item"]]
        response_id: Optional[str]
        role: Literal[RealtimeConversationItemMessageType.USER]
        status: Optional[Literal["completed", "incomplete", "in_progress"]]
        type: Union[str, RealtimeConversationItemType]

        @overload
        def __init__(
                self, 
                *, 
                content: list[RealtimeConversationItemMessageUserContent], 
                id: Optional[str] = ..., 
                object: Optional[Literal[item]] = ..., 
                status: Optional[Literal[completed, incomplete, in_progress]] = ..., 
                type: Literal[RealtimeConversationItemType.MESSAGE]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemMessageUserContent(_Model):
        audio: Optional[str]
        detail: Optional[Literal["auto", "low", "high"]]
        image_url: Optional[str]
        text: Optional[str]
        transcript: Optional[str]
        type: Optional[Literal["input_text", "input_audio", "input_image"]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[str] = ..., 
                detail: Optional[Literal[auto, low, high]] = ..., 
                image_url: Optional[str] = ..., 
                text: Optional[str] = ..., 
                transcript: Optional[str] = ..., 
                type: Optional[Literal[input_text, input_audio, input_image]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeConversationItemType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FUNCTION_CALL = "function_call"
        FUNCTION_CALL_OUTPUT = "function_call_output"
        MCP_APPROVAL_REQUEST = "mcp_approval_request"
        MCP_APPROVAL_RESPONSE = "mcp_approval_response"
        MCP_CALL = "mcp_call"
        MCP_LIST_TOOLS = "mcp_list_tools"
        MESSAGE = "message"
        SYSTEM_TOOL = "system_tool"


    class azure.ai.projects.models.RealtimeFunctionTool(_Model):
        description: Optional[str]
        name: Optional[str]
        parameters: Optional[RealtimeFunctionToolParameters]
        type: Optional[Literal["function"]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                parameters: Optional[RealtimeFunctionToolParameters] = ..., 
                type: Optional[Literal[function]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeFunctionToolParameters(_Model):


    class azure.ai.projects.models.RealtimeMCPApprovalRequest(RealtimeConversationItem, discriminator='mcp_approval_request'):
        arguments: str
        created_at: Optional[datetime]
        id: str
        name: str
        response_id: Optional[str]
        server_label: str
        type: Literal[RealtimeConversationItemType.MCP_APPROVAL_REQUEST]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                id: str, 
                name: str, 
                server_label: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMCPApprovalResponse(RealtimeConversationItem, discriminator='mcp_approval_response'):
        approval_request_id: str
        approve: bool
        created_at: Optional[datetime]
        id: str
        reason: Optional[str]
        response_id: Optional[str]
        type: Literal[RealtimeConversationItemType.MCP_APPROVAL_RESPONSE]

        @overload
        def __init__(
                self, 
                *, 
                approval_request_id: str, 
                approve: bool, 
                id: str, 
                reason: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMCPError(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMCPHTTPError(RealtimeMCPError, discriminator='http_error'):
        code: int
        message: str
        type: Literal[RealtimeMcpErrorType.HTTP_ERROR]

        @overload
        def __init__(
                self, 
                *, 
                code: int, 
                message: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMCPListTools(RealtimeConversationItem, discriminator='mcp_list_tools'):
        created_at: Optional[datetime]
        id: Optional[str]
        response_id: Optional[str]
        server_label: str
        tools: list[MCPListToolsTool]
        type: Literal[RealtimeConversationItemType.MCP_LIST_TOOLS]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ..., 
                server_label: str, 
                tools: list[MCPListToolsTool]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMCPProtocolError(RealtimeMCPError, discriminator='protocol_error'):
        code: int
        message: str
        type: Literal[RealtimeMcpErrorType.PROTOCOL_ERROR]

        @overload
        def __init__(
                self, 
                *, 
                code: int, 
                message: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMCPToolCall(RealtimeConversationItem, discriminator='mcp_call'):
        approval_request_id: Optional[str]
        arguments: str
        created_at: Optional[datetime]
        error: Optional[RealtimeMCPError]
        id: str
        name: str
        output: Optional[str]
        response_id: Optional[str]
        server_label: str
        type: Literal[RealtimeConversationItemType.MCP_CALL]

        @overload
        def __init__(
                self, 
                *, 
                approval_request_id: Optional[str] = ..., 
                arguments: str, 
                error: Optional[RealtimeMCPError] = ..., 
                id: str, 
                name: str, 
                output: Optional[str] = ..., 
                server_label: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMCPToolExecutionError(RealtimeMCPError, discriminator='tool_execution_error'):
        message: str
        type: Literal[RealtimeMcpErrorType.TOOL_EXECUTION_ERROR]

        @overload
        def __init__(
                self, 
                *, 
                message: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeMcpErrorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HTTP_ERROR = "http_error"
        PROTOCOL_ERROR = "protocol_error"
        TOOL_EXECUTION_ERROR = "tool_execution_error"


    class azure.ai.projects.models.RealtimeReasoning(_Model):
        effort: Optional[Union[str, RealtimeReasoningEffort]]

        @overload
        def __init__(
                self, 
                *, 
                effort: Optional[Union[str, RealtimeReasoningEffort]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeReasoningEffort(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MEDIUM = "medium"
        MINIMAL = "minimal"
        XHIGH = "xhigh"


    class azure.ai.projects.models.RealtimeResponseInputAudio(_Model):
        audio: str
        transcript: Optional[str]
        type: Literal["input_audio"]

        @overload
        def __init__(
                self, 
                *, 
                audio: str, 
                transcript: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputFunctionCall(_Model):
        arguments: str
        call_id: str
        id: Optional[str]
        name: str
        status: Optional[Literal["completed", "incomplete"]]
        type: Literal["function_call"]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                call_id: str, 
                id: Optional[str] = ..., 
                name: str, 
                status: Optional[Literal[completed, incomplete]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputFunctionCallOutput(_Model):
        call_id: str
        id: Optional[str]
        output: str
        status: Optional[Literal["completed", "incomplete"]]
        type: Literal["function_call_output"]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                id: Optional[str] = ..., 
                output: str, 
                status: Optional[Literal[completed, incomplete]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputImage(_Model):
        detail: Optional[Literal["auto", "low", "high"]]
        image_url: str
        type: Literal["input_image"]

        @overload
        def __init__(
                self, 
                *, 
                detail: Optional[Literal[low, high, auto]] = ..., 
                image_url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputMessage(_Model):
        role: str

        @overload
        def __init__(
                self, 
                *, 
                role: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputMessageAssistant(RealtimeResponseInputMessage, discriminator='assistant'):
        content: list[RealtimeResponseInputMessageAssistantContent]
        id: Optional[str]
        role: Literal[RealtimeResponseInputMessageType.ASSISTANT]
        status: Optional[Literal["completed", "incomplete"]]
        type: Literal["message"]

        @overload
        def __init__(
                self, 
                *, 
                content: list[RealtimeResponseInputMessageAssistantContent], 
                id: Optional[str] = ..., 
                status: Optional[Literal[completed, incomplete]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputMessageAssistantContent(_Model):
        text: str
        type: Literal["output_text"]

        @overload
        def __init__(
                self, 
                *, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputMessageDeveloper(RealtimeResponseInputMessage, discriminator='developer'):
        content: list[RealtimeResponseInputText]
        id: Optional[str]
        role: Literal[RealtimeResponseInputMessageType.DEVELOPER]
        status: Optional[Literal["completed", "incomplete"]]
        type: Literal["message"]

        @overload
        def __init__(
                self, 
                *, 
                content: list[RealtimeResponseInputText], 
                id: Optional[str] = ..., 
                status: Optional[Literal[completed, incomplete]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputMessageSystem(RealtimeResponseInputMessage, discriminator='system'):
        content: list[RealtimeResponseInputText]
        id: Optional[str]
        role: Literal[RealtimeResponseInputMessageType.SYSTEM]
        status: Optional[Literal["completed", "incomplete"]]
        type: Literal["message"]

        @overload
        def __init__(
                self, 
                *, 
                content: list[RealtimeResponseInputText], 
                id: Optional[str] = ..., 
                status: Optional[Literal[completed, incomplete]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputMessageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASSISTANT = "assistant"
        DEVELOPER = "developer"
        SYSTEM = "system"
        USER = "user"


    class azure.ai.projects.models.RealtimeResponseInputMessageUser(RealtimeResponseInputMessage, discriminator='user'):
        content: list[Union[RealtimeResponseInputText, RealtimeResponseInputAudio, RealtimeResponseInputImage]]
        id: Optional[str]
        role: Literal[RealtimeResponseInputMessageType.USER]
        status: Optional[Literal["completed", "incomplete"]]
        type: Literal["message"]

        @overload
        def __init__(
                self, 
                *, 
                content: list[Union[RealtimeResponseInputText, RealtimeResponseInputAudio, RealtimeResponseInputImage]], 
                id: Optional[str] = ..., 
                status: Optional[Literal[completed, incomplete]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseInputText(_Model):
        text: str
        type: Literal["input_text"]

        @overload
        def __init__(
                self, 
                *, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseItemReference(_Model):
        id: str
        type: Literal["item_reference"]

        @overload
        def __init__(
                self, 
                *, 
                id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseStatusDetails(_Model):
        error: Optional[RealtimeResponseStatusDetailsError]
        reason: Optional[Literal["turn_detected", "client_cancelled", "max_output_tokens", "content_filter"]]
        type: Optional[Literal["completed", "cancelled", "failed", "incomplete"]]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[RealtimeResponseStatusDetailsError] = ..., 
                reason: Optional[Literal[turn_detected, client_cancelled, max_output_tokens, content_filter]] = ..., 
                type: Optional[Literal[completed, cancelled, failed, incomplete]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseStatusDetailsError(_Model):
        code: Optional[str]
        message: Optional[str]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                message: Optional[str] = ..., 
                type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseUsage(_Model):
        input_token_details: Optional[RealtimeResponseUsageInputTokenDetails]
        input_tokens: Optional[int]
        output_token_details: Optional[RealtimeResponseUsageOutputTokenDetails]
        output_tokens: Optional[int]
        total_tokens: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                input_token_details: Optional[RealtimeResponseUsageInputTokenDetails] = ..., 
                input_tokens: Optional[int] = ..., 
                output_token_details: Optional[RealtimeResponseUsageOutputTokenDetails] = ..., 
                output_tokens: Optional[int] = ..., 
                total_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseUsageInputTokenDetails(_Model):
        audio_tokens: Optional[int]
        cached_tokens: Optional[int]
        cached_tokens_details: Optional[RealtimeResponseUsageInputTokenDetailsCachedTokensDetails]
        image_tokens: Optional[int]
        text_tokens: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                audio_tokens: Optional[int] = ..., 
                cached_tokens: Optional[int] = ..., 
                cached_tokens_details: Optional[RealtimeResponseUsageInputTokenDetailsCachedTokensDetails] = ..., 
                image_tokens: Optional[int] = ..., 
                text_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseUsageInputTokenDetailsCachedTokensDetails(_Model):
        audio_tokens: Optional[int]
        image_tokens: Optional[int]
        text_tokens: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                audio_tokens: Optional[int] = ..., 
                image_tokens: Optional[int] = ..., 
                text_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeResponseUsageOutputTokenDetails(_Model):
        audio_tokens: Optional[int]
        text_tokens: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                audio_tokens: Optional[int] = ..., 
                text_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEvent(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemAdded(RealtimeServerEvent, discriminator='conversation.item.added'):
        event_id: str
        item: RealtimeConversationItem
        previous_item_id: Optional[str]
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_ADDED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item: RealtimeConversationItem, 
                previous_item_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemCreated(RealtimeServerEvent, discriminator='conversation.item.created'):
        event_id: str
        item: RealtimeConversationItem
        previous_item_id: Optional[str]
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_CREATED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item: RealtimeConversationItem, 
                previous_item_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemDeleted(RealtimeServerEvent, discriminator='conversation.item.deleted'):
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_DELETED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemDone(RealtimeServerEvent, discriminator='conversation.item.done'):
        event_id: str
        item: RealtimeConversationItem
        previous_item_id: Optional[str]
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_DONE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item: RealtimeConversationItem, 
                previous_item_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemInputAudioTranscriptionCompleted(RealtimeServerEvent, discriminator='conversation.item.input_audio_transcription.completed'):
        content_index: int
        event_id: str
        item_id: str
        languages: Optional[list[TranscriptionLanguage]]
        logprobs: Optional[list[LogProbProperties]]
        phrases: Optional[list[VoiceAgentTranscriptionPhrase]]
        transcript: str
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_COMPLETED]
        usage: Union[TranscriptTextUsageTokens, TranscriptTextUsageDuration]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                languages: Optional[list[TranscriptionLanguage]] = ..., 
                logprobs: Optional[list[LogProbProperties]] = ..., 
                phrases: Optional[list[VoiceAgentTranscriptionPhrase]] = ..., 
                transcript: str, 
                usage: Union[TranscriptTextUsageTokens, TranscriptTextUsageDuration]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemInputAudioTranscriptionDelta(RealtimeServerEvent, discriminator='conversation.item.input_audio_transcription.delta'):
        content_index: Optional[int]
        delta: Optional[str]
        event_id: str
        item_id: str
        logprobs: Optional[list[LogProbProperties]]
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                content_index: Optional[int] = ..., 
                delta: Optional[str] = ..., 
                event_id: str, 
                item_id: str, 
                logprobs: Optional[list[LogProbProperties]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemInputAudioTranscriptionFailed(RealtimeServerEvent, discriminator='conversation.item.input_audio_transcription.failed'):
        content_index: int
        error: RealtimeServerEventConversationItemInputAudioTranscriptionFailedError
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_FAILED]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                error: RealtimeServerEventConversationItemInputAudioTranscriptionFailedError, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemInputAudioTranscriptionFailedError(_Model):
        code: Optional[str]
        message: Optional[str]
        param: Optional[str]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                message: Optional[str] = ..., 
                param: Optional[str] = ..., 
                type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemInputAudioTranscriptionSegment(RealtimeServerEvent, discriminator='conversation.item.input_audio_transcription.segment'):
        content_index: int
        end: float
        event_id: str
        id: str
        item_id: str
        speaker: str
        start: float
        text: str
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_SEGMENT]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                end: float, 
                event_id: str, 
                id: str, 
                item_id: str, 
                speaker: str, 
                start: float, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemRetrieved(RealtimeServerEvent, discriminator='conversation.item.retrieved'):
        event_id: str
        item: RealtimeConversationItem
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_RETRIEVED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item: RealtimeConversationItem
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventConversationItemTruncated(RealtimeServerEvent, discriminator='conversation.item.truncated'):
        audio_end_ms: int
        content_index: int
        event_id: str
        item: Optional[RealtimeConversationItem]
        item_id: str
        type: Literal[RealtimeServerEventType.CONVERSATION_ITEM_TRUNCATED]

        @overload
        def __init__(
                self, 
                *, 
                audio_end_ms: int, 
                content_index: int, 
                event_id: str, 
                item: Optional[RealtimeConversationItem] = ..., 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventError(_Model):
        error: RealtimeServerEventErrorError
        event_id: str
        type: Literal["error"]

        @overload
        def __init__(
                self, 
                *, 
                error: RealtimeServerEventErrorError, 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventErrorError(_Model):
        code: Optional[str]
        event_id: Optional[str]
        message: str
        param: Optional[str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                event_id: Optional[str] = ..., 
                message: str, 
                param: Optional[str] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventInputAudioBufferCleared(RealtimeServerEvent, discriminator='input_audio_buffer.cleared'):
        event_id: str
        type: Literal[RealtimeServerEventType.INPUT_AUDIO_BUFFER_CLEARED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventInputAudioBufferCommitted(RealtimeServerEvent, discriminator='input_audio_buffer.committed'):
        event_id: str
        item_id: str
        previous_item_id: Optional[str]
        type: Literal[RealtimeServerEventType.INPUT_AUDIO_BUFFER_COMMITTED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str, 
                previous_item_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventInputAudioBufferSpeechStarted(RealtimeServerEvent, discriminator='input_audio_buffer.speech_started'):
        audio_start_ms: int
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.INPUT_AUDIO_BUFFER_SPEECH_STARTED]

        @overload
        def __init__(
                self, 
                *, 
                audio_start_ms: int, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventInputAudioBufferSpeechStopped(RealtimeServerEvent, discriminator='input_audio_buffer.speech_stopped'):
        audio_end_ms: int
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.INPUT_AUDIO_BUFFER_SPEECH_STOPPED]

        @overload
        def __init__(
                self, 
                *, 
                audio_end_ms: int, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventInputAudioBufferTimeoutTriggered(RealtimeServerEvent, discriminator='input_audio_buffer.timeout_triggered'):
        audio_end_ms: int
        audio_start_ms: int
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.INPUT_AUDIO_BUFFER_TIMEOUT_TRIGGERED]

        @overload
        def __init__(
                self, 
                *, 
                audio_end_ms: int, 
                audio_start_ms: int, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventMCPListToolsCompleted(RealtimeServerEvent, discriminator='mcp_list_tools.completed'):
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.MCP_LIST_TOOLS_COMPLETED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventMCPListToolsFailed(RealtimeServerEvent, discriminator='mcp_list_tools.failed'):
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.MCP_LIST_TOOLS_FAILED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventMCPListToolsInProgress(RealtimeServerEvent, discriminator='mcp_list_tools.in_progress'):
        event_id: str
        item_id: str
        type: Literal[RealtimeServerEventType.MCP_LIST_TOOLS_IN_PROGRESS]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventOutputAudioBufferCleared(RealtimeServerEvent, discriminator='output_audio_buffer.cleared'):
        event_id: str
        response_id: str
        type: Literal[RealtimeServerEventType.OUTPUT_AUDIO_BUFFER_CLEARED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventOutputAudioBufferStarted(RealtimeServerEvent, discriminator='output_audio_buffer.started'):
        event_id: str
        response_id: str
        type: Literal[RealtimeServerEventType.OUTPUT_AUDIO_BUFFER_STARTED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventOutputAudioBufferStopped(RealtimeServerEvent, discriminator='output_audio_buffer.stopped'):
        event_id: str
        response_id: str
        type: Literal[RealtimeServerEventType.OUTPUT_AUDIO_BUFFER_STOPPED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventRateLimitsUpdated(RealtimeServerEvent, discriminator='rate_limits.updated'):
        event_id: str
        rate_limits: list[RealtimeServerEventRateLimitsUpdatedRateLimits]
        type: Literal[RealtimeServerEventType.RATE_LIMITS_UPDATED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                rate_limits: list[RealtimeServerEventRateLimitsUpdatedRateLimits]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventRateLimitsUpdatedRateLimits(_Model):
        limit: Optional[int]
        name: Optional[Literal["requests", "tokens"]]
        remaining: Optional[int]
        reset_seconds: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                limit: Optional[int] = ..., 
                name: Optional[Literal[requests, tokens]] = ..., 
                remaining: Optional[int] = ..., 
                reset_seconds: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseAudioDelta(RealtimeServerEvent, discriminator='response.output_audio.delta'):
        content_index: int
        delta: bytes
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_AUDIO_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                delta: bytes, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseAudioDone(RealtimeServerEvent, discriminator='response.output_audio.done'):
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_AUDIO_DONE]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseAudioTranscriptDelta(RealtimeServerEvent, discriminator='response.output_audio_transcript.delta'):
        content_index: int
        delta: str
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_AUDIO_TRANSCRIPT_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                delta: str, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseAudioTranscriptDone(RealtimeServerEvent, discriminator='response.output_audio_transcript.done'):
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        transcript: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_AUDIO_TRANSCRIPT_DONE]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str, 
                transcript: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseContentPartAdded(RealtimeServerEvent, discriminator='response.content_part.added'):
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        part: RealtimeServerEventResponseContentPartAddedPart
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_CONTENT_PART_ADDED]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                part: RealtimeServerEventResponseContentPartAddedPart, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseContentPartAddedPart(_Model):
        audio: Optional[str]
        text: Optional[str]
        transcript: Optional[str]
        type: Optional[Literal["audio", "text"]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[str] = ..., 
                text: Optional[str] = ..., 
                transcript: Optional[str] = ..., 
                type: Optional[Literal[audio, text]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseContentPartDone(RealtimeServerEvent, discriminator='response.content_part.done'):
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        part: RealtimeServerEventResponseContentPartDonePart
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_CONTENT_PART_DONE]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                part: RealtimeServerEventResponseContentPartDonePart, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseContentPartDonePart(_Model):
        audio: Optional[str]
        format: Optional[RealtimeAudioFormats]
        text: Optional[str]
        transcript: Optional[str]
        type: Optional[Literal["audio", "text"]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[str] = ..., 
                format: Optional[RealtimeAudioFormats] = ..., 
                text: Optional[str] = ..., 
                transcript: Optional[str] = ..., 
                type: Optional[Literal[audio, text]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseCreated(RealtimeServerEvent, discriminator='response.created'):
        event_id: str
        response: VoiceAgentRealtimeResponse
        type: Literal[RealtimeServerEventType.RESPONSE_CREATED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                response: VoiceAgentRealtimeResponse
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseDone(RealtimeServerEvent, discriminator='response.done'):
        event_id: str
        response: VoiceAgentRealtimeResponse
        type: Literal[RealtimeServerEventType.RESPONSE_DONE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                response: VoiceAgentRealtimeResponse
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseFunctionCallArgumentsDelta(RealtimeServerEvent, discriminator='response.function_call_arguments.delta'):
        call_id: str
        delta: str
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_FUNCTION_CALL_ARGUMENTS_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                delta: str, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseFunctionCallArgumentsDone(RealtimeServerEvent, discriminator='response.function_call_arguments.done'):
        arguments: str
        call_id: str
        event_id: str
        item_id: str
        name: str
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_FUNCTION_CALL_ARGUMENTS_DONE]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                call_id: str, 
                event_id: str, 
                item_id: str, 
                name: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseMCPCallArgumentsDelta(RealtimeServerEvent, discriminator='response.mcp_call_arguments.delta'):
        delta: str
        event_id: str
        item_id: str
        obfuscation: Optional[str]
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_MCP_CALL_ARGUMENTS_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                delta: str, 
                event_id: str, 
                item_id: str, 
                obfuscation: Optional[str] = ..., 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseMCPCallArgumentsDone(RealtimeServerEvent, discriminator='response.mcp_call_arguments.done'):
        arguments: str
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_MCP_CALL_ARGUMENTS_DONE]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseMCPCallCompleted(RealtimeServerEvent, discriminator='response.mcp_call.completed'):
        event_id: str
        item_id: str
        output_index: int
        type: Literal[RealtimeServerEventType.RESPONSE_MCP_CALL_COMPLETED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str, 
                output_index: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseMCPCallFailed(RealtimeServerEvent, discriminator='response.mcp_call.failed'):
        event_id: str
        item_id: str
        output_index: int
        type: Literal[RealtimeServerEventType.RESPONSE_MCP_CALL_FAILED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str, 
                output_index: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseMCPCallInProgress(RealtimeServerEvent, discriminator='response.mcp_call.in_progress'):
        event_id: str
        item_id: str
        output_index: int
        type: Literal[RealtimeServerEventType.RESPONSE_MCP_CALL_IN_PROGRESS]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str, 
                output_index: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseOutputItemAdded(RealtimeServerEvent, discriminator='response.output_item.added'):
        event_id: str
        item: RealtimeConversationItem
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_ITEM_ADDED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item: RealtimeConversationItem, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseOutputItemDone(RealtimeServerEvent, discriminator='response.output_item.done'):
        event_id: str
        item: RealtimeConversationItem
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_ITEM_DONE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item: RealtimeConversationItem, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseTextDelta(RealtimeServerEvent, discriminator='response.output_text.delta'):
        content_index: int
        delta: str
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_TEXT_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                delta: str, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventResponseTextDone(RealtimeServerEvent, discriminator='response.output_text.done'):
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        text: str
        type: Literal[RealtimeServerEventType.RESPONSE_OUTPUT_TEXT_DONE]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventSessionCreated(RealtimeServerEvent, discriminator='session.created'):
        conversation_id: Optional[str]
        event_id: str
        session: VoiceAgentSessionResponse
        type: Literal[RealtimeServerEventType.SESSION_CREATED]

        @overload
        def __init__(
                self, 
                *, 
                conversation_id: Optional[str] = ..., 
                event_id: str, 
                session: VoiceAgentSessionResponse
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventSessionUpdated(RealtimeServerEvent, discriminator='session.updated'):
        event_id: str
        session: VoiceAgentSessionResponse
        type: Literal[RealtimeServerEventType.SESSION_UPDATED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                session: VoiceAgentSessionResponse
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RealtimeServerEventType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONVERSATION_CREATED = "conversation.created"
        CONVERSATION_ITEM_ADDED = "conversation.item.added"
        CONVERSATION_ITEM_CREATED = "conversation.item.created"
        CONVERSATION_ITEM_DELETED = "conversation.item.deleted"
        CONVERSATION_ITEM_DONE = "conversation.item.done"
        CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_COMPLETED = "conversation.item.input_audio_transcription.completed"
        CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_DELTA = "conversation.item.input_audio_transcription.delta"
        CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_FAILED = "conversation.item.input_audio_transcription.failed"
        CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_SEGMENT = "conversation.item.input_audio_transcription.segment"
        CONVERSATION_ITEM_RETRIEVED = "conversation.item.retrieved"
        CONVERSATION_ITEM_TRUNCATED = "conversation.item.truncated"
        ERROR = "error"
        INPUT_AUDIO_BUFFER_CLEARED = "input_audio_buffer.cleared"
        INPUT_AUDIO_BUFFER_COMMITTED = "input_audio_buffer.committed"
        INPUT_AUDIO_BUFFER_DTMF_EVENT_RECEIVED = "input_audio_buffer.dtmf_event_received"
        INPUT_AUDIO_BUFFER_SPEECH_STARTED = "input_audio_buffer.speech_started"
        INPUT_AUDIO_BUFFER_SPEECH_STOPPED = "input_audio_buffer.speech_stopped"
        INPUT_AUDIO_BUFFER_TIMEOUT_TRIGGERED = "input_audio_buffer.timeout_triggered"
        INPUT_COLLECTION_STATUS = "input_collection.status"
        MCP_LIST_TOOLS_COMPLETED = "mcp_list_tools.completed"
        MCP_LIST_TOOLS_FAILED = "mcp_list_tools.failed"
        MCP_LIST_TOOLS_IN_PROGRESS = "mcp_list_tools.in_progress"
        OUTPUT_AUDIO_BUFFER_CLEARED = "output_audio_buffer.cleared"
        OUTPUT_AUDIO_BUFFER_STARTED = "output_audio_buffer.started"
        OUTPUT_AUDIO_BUFFER_STOPPED = "output_audio_buffer.stopped"
        RATE_LIMITS_UPDATED = "rate_limits.updated"
        RESPONSE_ANIMATION_BLENDSHAPES_DELTA = "response.animation_blendshapes.delta"
        RESPONSE_ANIMATION_BLENDSHAPES_DONE = "response.animation_blendshapes.done"
        RESPONSE_ANIMATION_VISEME_DELTA = "response.animation_viseme.delta"
        RESPONSE_ANIMATION_VISEME_DONE = "response.animation_viseme.done"
        RESPONSE_AUDIO_TIMESTAMP_DELTA = "response.audio_timestamp.delta"
        RESPONSE_AUDIO_TIMESTAMP_DONE = "response.audio_timestamp.done"
        RESPONSE_CONTENT_PART_ADDED = "response.content_part.added"
        RESPONSE_CONTENT_PART_DONE = "response.content_part.done"
        RESPONSE_CREATED = "response.created"
        RESPONSE_DONE = "response.done"
        RESPONSE_FUNCTION_CALL_ARGUMENTS_DELTA = "response.function_call_arguments.delta"
        RESPONSE_FUNCTION_CALL_ARGUMENTS_DONE = "response.function_call_arguments.done"
        RESPONSE_MCP_CALL_ARGUMENTS_DELTA = "response.mcp_call_arguments.delta"
        RESPONSE_MCP_CALL_ARGUMENTS_DONE = "response.mcp_call_arguments.done"
        RESPONSE_MCP_CALL_COMPLETED = "response.mcp_call.completed"
        RESPONSE_MCP_CALL_FAILED = "response.mcp_call.failed"
        RESPONSE_MCP_CALL_IN_PROGRESS = "response.mcp_call.in_progress"
        RESPONSE_OUTPUT_AUDIO_DELTA = "response.output_audio.delta"
        RESPONSE_OUTPUT_AUDIO_DONE = "response.output_audio.done"
        RESPONSE_OUTPUT_AUDIO_TRANSCRIPT_DELTA = "response.output_audio_transcript.delta"
        RESPONSE_OUTPUT_AUDIO_TRANSCRIPT_DONE = "response.output_audio_transcript.done"
        RESPONSE_OUTPUT_ITEM_ADDED = "response.output_item.added"
        RESPONSE_OUTPUT_ITEM_DONE = "response.output_item.done"
        RESPONSE_OUTPUT_TEXT_DELTA = "response.output_text.delta"
        RESPONSE_OUTPUT_TEXT_DONE = "response.output_text.done"
        RESPONSE_SYSTEM_TOOL_ARGUMENTS_DELTA = "response.system_tool_arguments.delta"
        RESPONSE_SYSTEM_TOOL_ARGUMENTS_DONE = "response.system_tool_arguments.done"
        RESPONSE_VIDEO_DELTA = "response.video.delta"
        RTC_CALL_ERROR = "rtc.call.error"
        RTC_CALL_SDP_CREATED = "rtc.call.sdp.created"
        SESSION_AVATAR_CONNECTING = "session.avatar.connecting"
        SESSION_AVATAR_SWITCH_TO_IDLE = "session.avatar.switch_to_idle"
        SESSION_AVATAR_SWITCH_TO_SPEAKING = "session.avatar.switch_to_speaking"
        SESSION_CREATED = "session.created"
        SESSION_HANDOFF_ABORTED = "session.handoff.aborted"
        SESSION_HANDOFF_COMPLETED = "session.handoff.completed"
        SESSION_HANDOFF_STARTED = "session.handoff.started"
        SESSION_SUBAGENT_ABORTED = "session.subagent.aborted"
        SESSION_SUBAGENT_COMPLETED = "session.subagent.completed"
        SESSION_SUBAGENT_STARTED = "session.subagent.started"
        SESSION_UPDATED = "session.updated"
        WARNING = "warning"


    class azure.ai.projects.models.Reasoning(_Model):
        context: Optional[Literal["auto", "current_turn", "all_turns"]]
        effort: Optional[Union[str, ReasoningEffort]]
        generate_summary: Optional[Literal["auto", "concise", "detailed"]]
        mode: Optional[Union[str, ReasoningModeEnum]]
        summary: Optional[Literal["auto", "concise", "detailed"]]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[Literal[auto, current_turn, all_turns]] = ..., 
                effort: Optional[Union[str, ReasoningEffort]] = ..., 
                generate_summary: Optional[Literal[auto, concise, detailed]] = ..., 
                mode: Optional[Union[str, ReasoningModeEnum]] = ..., 
                summary: Optional[Literal[auto, concise, detailed]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ReasoningEffort(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MAX = "max"
        MEDIUM = "medium"
        MINIMAL = "minimal"
        NONE = "none"
        XHIGH = "xhigh"


    class azure.ai.projects.models.ReasoningEffortEnum(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MAX = "max"
        MEDIUM = "medium"
        MINIMAL = "minimal"
        NONE = "none"
        XHIGH = "xhigh"


    class azure.ai.projects.models.ReasoningModeEnum(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PRO = "pro"
        STANDARD = "standard"


    class azure.ai.projects.models.RecurrenceSchedule(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RecurrenceTrigger(Trigger, discriminator='Recurrence'):
        end_time: Optional[datetime]
        interval: int
        schedule: RecurrenceSchedule
        start_time: Optional[datetime]
        time_zone: Optional[str]
        type: Literal[TriggerType.RECURRENCE]

        @overload
        def __init__(
                self, 
                *, 
                end_time: Optional[datetime] = ..., 
                interval: int, 
                schedule: RecurrenceSchedule, 
                start_time: Optional[datetime] = ..., 
                time_zone: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RecurrenceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DAILY = "Daily"
        HOURLY = "Hourly"
        MONTHLY = "Monthly"
        WEEKLY = "Weekly"


    class azure.ai.projects.models.RedTeam(_Model):
        application_scenario: Optional[str]
        attack_strategies: Optional[list[Union[str, AttackStrategy]]]
        display_name: Optional[str]
        name: str
        num_turns: Optional[int]
        properties: Optional[dict[str, str]]
        risk_categories: Optional[list[Union[str, RiskCategory]]]
        simulation_only: Optional[bool]
        status: Optional[str]
        tags: Optional[dict[str, str]]
        target: RedTeamTargetConfig

        @overload
        def __init__(
                self, 
                *, 
                application_scenario: Optional[str] = ..., 
                attack_strategies: Optional[list[Union[str, AttackStrategy]]] = ..., 
                display_name: Optional[str] = ..., 
                num_turns: Optional[int] = ..., 
                properties: Optional[dict[str, str]] = ..., 
                risk_categories: Optional[list[Union[str, RiskCategory]]] = ..., 
                simulation_only: Optional[bool] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                target: RedTeamTargetConfig
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RedTeamEvalRunDataSource(TypedDict, total=False):
        item_generation_params: Required[Any]
        target: Required[Union[AzureAIAgentTargetParam, AzureAIModelTargetParam, dict[str, Any]]]
        type: Required[Literal["azure_ai_red_team"]]


    class azure.ai.projects.models.RedTeamItemGenerationParams(ItemGenerationParams, discriminator='red_team'):
        attack_strategies: list[Union[str, AttackStrategy]]
        num_turns: int
        type: Literal[ItemGenerationParamsType.RED_TEAM]

        @overload
        def __init__(
                self, 
                *, 
                attack_strategies: list[Union[str, AttackStrategy]], 
                num_turns: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RedTeamSeedPromptsItemGenerationParams(ItemGenerationParams, discriminator='red_team_seed_prompts'):
        attack_strategies: list[Union[str, AttackStrategy]]
        num_turns: int
        source: EvalJsonlFileContentSource
        type: Literal[ItemGenerationParamsType.RED_TEAM_SEED_PROMPTS]

        @overload
        def __init__(
                self, 
                *, 
                attack_strategies: list[Union[str, AttackStrategy]], 
                num_turns: int, 
                source: EvalJsonlFileContentSource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RedTeamTargetConfig(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RedTeamTaxonomyItemGenerationParams(ItemGenerationParams, discriminator='red_team_taxonomy'):
        attack_strategies: list[Union[str, AttackStrategy]]
        num_turns: int
        source: EvalJsonlFileContentSource
        type: Literal[ItemGenerationParamsType.RED_TEAM_TAXONOMY]

        @overload
        def __init__(
                self, 
                *, 
                attack_strategies: list[Union[str, AttackStrategy]], 
                num_turns: int, 
                source: EvalJsonlFileContentSource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ReinforcementFineTuningDataGenerationJob(DataGenerationJob, discriminator='reinforcement_finetuning_preview'):
        created_at: datetime
        error: ApiError
        finished_at: datetime
        generation_configuration: DataGenerationJobConfiguration
        id: str
        name: str
        output_configuration: Optional[ReinforcementFineTuningDataGenerationJobOutputConfiguration]
        result: DataGenerationJobResult
        scenario: Literal[DataGenerationJobScenario.REINFORCEMENT_FINETUNING_PREVIEW]
        sources: list[DataGenerationJobSource]
        status: Union[str, JobStatus]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                output_configuration: Optional[ReinforcementFineTuningDataGenerationJobOutputConfiguration] = ..., 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ReinforcementFineTuningDataGenerationJobInputs(DataGenerationJobInputs, discriminator='reinforcement_finetuning_preview'):
        generation_configuration: DataGenerationJobConfiguration
        name: str
        output_configuration: Optional[ReinforcementFineTuningDataGenerationJobOutputConfiguration]
        scenario: Literal[DataGenerationJobScenario.REINFORCEMENT_FINETUNING_PREVIEW]
        sources: list[DataGenerationJobSource]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                output_configuration: Optional[ReinforcementFineTuningDataGenerationJobOutputConfiguration] = ..., 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ReinforcementFineTuningDataGenerationJobOutputConfiguration(_Model):
        merge_file_id: Optional[str]
        name: str
        write_mode: Optional[Union[str, DataGenerationJobOutputWriteMode]]

        @overload
        def __init__(
                self, 
                *, 
                merge_file_id: Optional[str] = ..., 
                name: str, 
                write_mode: Optional[Union[str, DataGenerationJobOutputWriteMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ReminderPreviewToolboxTool(ToolboxTool, discriminator='reminder_preview'):
        description: str
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.REMINDER_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ResponseFormatJsonObject(_Model):
        type: Literal["json_object"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.ResponseFormatJsonSchema(CreateChatCompletionRequestResponseFormat, discriminator='json_schema'):
        json_schema: ResponseFormatJsonSchemaJsonSchema
        type: Literal[CreateChatCompletionRequestResponseFormatType.JSON_SCHEMA]

        @overload
        def __init__(
                self, 
                *, 
                json_schema: ResponseFormatJsonSchemaJsonSchema
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ResponseFormatJsonSchemaJsonSchema(_Model):
        description: Optional[str]
        name: str
        schema: Optional[dict[str, Any]]
        strict: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                schema: Optional[dict[str, Any]] = ..., 
                strict: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ResponseFormatText(_Model):
        type: Literal["text"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.ResponseRetrievalItemGenerationParams(TypedDict, total=False):
        key "max_num_turns": int
        data_mapping: Required[Dict[str, str]]
        source: Required[Union[SourceFileContent, SourceFileID]]
        type: Required[Literal["response_retrieval"]]


    class azure.ai.projects.models.ResponseUsageInputTokensDetails(_Model):
        cache_write_tokens: int
        cache_write_tokens_details: Optional[CacheWriteTokensDetails]
        cached_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                cache_write_tokens: int, 
                cache_write_tokens_details: Optional[CacheWriteTokensDetails] = ..., 
                cached_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ResponseUsageOutputTokensDetails(_Model):
        reasoning_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                reasoning_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ResponseUsageResource(_Model):
        input_tokens: int
        input_tokens_details: InputTokensDetailsResource
        output_tokens: int
        output_tokens_details: OutputTokensDetailsResource
        total_tokens: int

        @overload
        def __init__(
                self, 
                *, 
                input_tokens: int, 
                input_tokens_details: InputTokensDetailsResource, 
                output_tokens: int, 
                output_tokens_details: OutputTokensDetailsResource, 
                total_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ResponsesProtocolConfiguration(_Model):


    class azure.ai.projects.models.RiskCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CODE_VULNERABILITY = "CodeVulnerability"
        HATE_UNFAIRNESS = "HateUnfairness"
        PROHIBITED_ACTIONS = "ProhibitedActions"
        PROTECTED_MATERIAL = "ProtectedMaterial"
        SELF_HARM = "SelfHarm"
        SENSITIVE_DATA_LEAKAGE = "SensitiveDataLeakage"
        SEXUAL = "Sexual"
        TASK_ADHERENCE = "TaskAdherence"
        UNGROUNDED_ATTRIBUTES = "UngroundedAttributes"
        VIOLENCE = "Violence"


    class azure.ai.projects.models.Routine(_Model):
        action: Optional[RoutineAction]
        created_at: Optional[datetime]
        description: Optional[str]
        enabled: bool
        name: Optional[str]
        triggers: Optional[dict[str, RoutineTrigger]]
        updated_at: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                action: Optional[RoutineAction] = ..., 
                created_at: Optional[datetime] = ..., 
                description: Optional[str] = ..., 
                enabled: bool, 
                name: Optional[str] = ..., 
                triggers: Optional[dict[str, RoutineTrigger]] = ..., 
                updated_at: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RoutineAction(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RoutineActionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVOKE_AGENT_INVOCATIONS_API = "invoke_agent_invocations_api"
        INVOKE_AGENT_RESPONSES_API = "invoke_agent_responses_api"


    class azure.ai.projects.models.RoutineAttemptSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EVENT_FIRE = "event_fire"
        MANUAL_DISPATCH = "manual_dispatch"
        QUEUED_DISPATCH = "queued_dispatch"
        SCHEDULE_DELIVERY = "schedule_delivery"
        TIMER_DELIVERY = "timer_delivery"


    class azure.ai.projects.models.RoutineAuthorization(_Model):
        identity: Optional[Union[str, RoutineDispatchIdentity]]

        @overload
        def __init__(
                self, 
                *, 
                identity: Optional[Union[str, RoutineDispatchIdentity]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RoutineDispatchIdentity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        CREATOR = "creator"


    class azure.ai.projects.models.RoutineDispatchPayload(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RoutineDispatchPayloadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVOKE_AGENT_INVOCATIONS_API = "invoke_agent_invocations_api"
        INVOKE_AGENT_RESPONSES_API = "invoke_agent_responses_api"


    class azure.ai.projects.models.RoutineRun(_Model):
        action_correlation_id: Optional[str]
        action_type: Optional[Union[str, RoutineActionType]]
        agent_endpoint_id: Optional[str]
        agent_id: Optional[str]
        attempt_source: Optional[Union[str, RoutineAttemptSource]]
        conversation_id: Optional[str]
        dispatch_id: Optional[str]
        ended_at: Optional[datetime]
        error_message: Optional[str]
        error_status_code: Optional[int]
        error_type: Optional[str]
        id: str
        phase: Optional[Union[str, RoutineRunPhase]]
        response_id: Optional[str]
        scheduled_fire_at: Optional[datetime]
        session_id: Optional[str]
        started_at: Optional[datetime]
        status: Optional[RoutineRunStatus]
        task_id: Optional[str]
        trigger_event_payload: Optional[dict[str, Any]]
        trigger_name: Optional[str]
        trigger_type: Optional[Union[str, RoutineTriggerType]]
        triggered_at: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                action_correlation_id: Optional[str] = ..., 
                action_type: Optional[Union[str, RoutineActionType]] = ..., 
                agent_endpoint_id: Optional[str] = ..., 
                agent_id: Optional[str] = ..., 
                attempt_source: Optional[Union[str, RoutineAttemptSource]] = ..., 
                conversation_id: Optional[str] = ..., 
                dispatch_id: Optional[str] = ..., 
                ended_at: Optional[datetime] = ..., 
                error_message: Optional[str] = ..., 
                error_status_code: Optional[int] = ..., 
                error_type: Optional[str] = ..., 
                phase: Optional[Union[str, RoutineRunPhase]] = ..., 
                response_id: Optional[str] = ..., 
                scheduled_fire_at: Optional[datetime] = ..., 
                session_id: Optional[str] = ..., 
                started_at: Optional[datetime] = ..., 
                status: Optional[RoutineRunStatus] = ..., 
                task_id: Optional[str] = ..., 
                trigger_event_payload: Optional[dict[str, Any]] = ..., 
                trigger_name: Optional[str] = ..., 
                trigger_type: Optional[Union[str, RoutineTriggerType]] = ..., 
                triggered_at: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RoutineRunPhase(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "completed"
        DISPATCHING = "dispatching"
        FAILED = "failed"
        QUEUED = "queued"


    class azure.ai.projects.models.RoutineTrigger(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RoutineTriggerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM = "custom"
        GITHUB_ISSUE = "github_issue"
        SCHEDULE = "schedule"
        TIMER = "timer"


    class azure.ai.projects.models.RubricBasedEvaluatorDefinition(EvaluatorDefinition, discriminator='rubric'):
        data_schema: dict[str, any]
        dimensions: list[Dimension]
        init_parameters: dict[str, any]
        metrics: dict[str, EvaluatorMetric]
        pass_threshold: Optional[float]
        scoring: Optional[RubricScoring]
        type: Literal[EvaluatorDefinitionType.RUBRIC]

        @overload
        def __init__(
                self, 
                *, 
                data_schema: Optional[dict[str, Any]] = ..., 
                dimensions: list[Dimension], 
                init_parameters: Optional[dict[str, Any]] = ..., 
                metrics: Optional[dict[str, EvaluatorMetric]] = ..., 
                pass_threshold: Optional[float] = ..., 
                scoring: Optional[RubricScoring] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RubricGenerationInputQualityWarning(_Model):
        code: Union[str, RubricGenerationInputQualityWarningCode]
        message: str
        severity: Union[str, RubricGenerationInputQualityWarningSeverity]
        source: Union[str, RubricGenerationInputQualityWarningSource]
        source_index: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                code: Union[str, RubricGenerationInputQualityWarningCode], 
                message: str, 
                severity: Union[str, RubricGenerationInputQualityWarningSeverity], 
                source: Union[str, RubricGenerationInputQualityWarningSource], 
                source_index: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RubricGenerationInputQualityWarningCode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EMPTY_AGENT_INSTRUCTIONS = "empty_agent_instructions"
        EMPTY_DATASET_CONTENT = "empty_dataset_content"
        EMPTY_PROMPT = "empty_prompt"
        INSUFFICIENT_TOTAL_INPUT = "insufficient_total_input"
        LOW_TRACE_COUNT = "low_trace_count"
        SHORT_AGENT_INSTRUCTIONS = "short_agent_instructions"
        SHORT_DATASET_CONTENT = "short_dataset_content"
        SHORT_PROMPT = "short_prompt"


    class azure.ai.projects.models.RubricGenerationInputQualityWarningSeverity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        WARNING = "warning"


    class azure.ai.projects.models.RubricGenerationInputQualityWarningSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        AGGREGATE = "aggregate"
        DATASET = "dataset"
        PROMPT = "prompt"


    class azure.ai.projects.models.RubricScoring(_Model):
        mode: Optional[Union[str, RubricScoringMode]]

        @overload
        def __init__(
                self, 
                *, 
                mode: Optional[Union[str, RubricScoringMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.RubricScoringMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BOOLEAN = "boolean"
        LIKERT = "likert"


    class azure.ai.projects.models.SASCredentials(BaseCredentials, discriminator='SAS'):
        sas_token: Optional[str]
        type: Literal[CredentialType.SAS]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SampleType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EVALUATION_RESULT_SAMPLE = "EvaluationResultSample"


    class azure.ai.projects.models.Schedule(_Model):
        description: Optional[str]
        display_name: Optional[str]
        enabled: bool
        properties: Optional[dict[str, str]]
        provisioning_status: Optional[Union[str, ScheduleProvisioningStatus]]
        schedule_id: str
        system_data: dict[str, str]
        tags: Optional[dict[str, str]]
        task: ScheduleTask
        trigger: Trigger

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                display_name: Optional[str] = ..., 
                enabled: bool, 
                properties: Optional[dict[str, str]] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                task: ScheduleTask, 
                trigger: Trigger
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ScheduleProvisioningStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.ai.projects.models.ScheduleRoutineTrigger(RoutineTrigger, discriminator='schedule'):
        cron_expression: str
        time_zone: str
        type: Literal[RoutineTriggerType.SCHEDULE]

        @overload
        def __init__(
                self, 
                *, 
                cron_expression: str, 
                time_zone: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ScheduleRun(_Model):
        error: Optional[str]
        properties: dict[str, str]
        run_id: str
        schedule_id: str
        success: bool
        trigger_time: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                schedule_id: str, 
                trigger_time: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ScheduleTask(_Model):
        configuration: Optional[dict[str, str]]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                configuration: Optional[dict[str, str]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ScheduleTaskType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EVALUATION = "Evaluation"
        INSIGHT = "Insight"


    class azure.ai.projects.models.ScoreProbabilityResource(_Model):
        label: str
        probability: float
        value: int

        @overload
        def __init__(
                self, 
                *, 
                label: str, 
                probability: float, 
                value: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SearchContentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMAGE = "image"
        TEXT = "text"


    class azure.ai.projects.models.SearchContextSize(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MEDIUM = "medium"


    class azure.ai.projects.models.ServiceEvaluatorDiagnosticActor(EvaluatorDiagnosticActor, discriminator='service'):
        id: str
        type: Literal[EvaluatorDiagnosticActorType.SERVICE]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SessionConfiguration(_Model):
        idle_timeout_seconds: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                idle_timeout_seconds: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SessionDirectoryEntry(_Model):
        is_directory: bool
        modified_time: datetime
        name: str
        size: int

        @overload
        def __init__(
                self, 
                *, 
                is_directory: bool, 
                modified_time: datetime, 
                name: str, 
                size: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SessionFileWriteResult(_Model):
        bytes_written: int
        path: str

        @overload
        def __init__(
                self, 
                *, 
                bytes_written: int, 
                path: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SessionLogEvent(_Model):
        data: str
        event: Union[str, SessionLogEventType]

        @overload
        def __init__(
                self, 
                *, 
                data: str, 
                event: Union[str, SessionLogEventType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SessionLogEventType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LOG = "log"


    class azure.ai.projects.models.SharepointGroundingToolParameters(_Model):
        project_connections: Optional[list[ToolProjectConnection]]

        @overload
        def __init__(
                self, 
                *, 
                project_connections: Optional[list[ToolProjectConnection]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SharepointPreviewTool(Tool, discriminator='sharepoint_grounding_preview'):
        sharepoint_grounding_preview: SharepointGroundingToolParameters
        type: Literal[ToolType.SHAREPOINT_GROUNDING_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                sharepoint_grounding_preview: SharepointGroundingToolParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ShellToolboxTool(ToolboxTool, discriminator='shell'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        description: str
        environment: ToolboxShellEnvironment
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.SHELL]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                description: Optional[str] = ..., 
                environment: ToolboxShellEnvironment, 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SimpleQnADataGenerationJobConfiguration(DataGenerationJobConfiguration, discriminator='simple_qna'):
        max_samples: int
        model_options: DataGenerationModelOptions
        question_types: Optional[list[Union[str, SimpleQnAFineTuningQuestionType]]]
        train_split: float
        type: Literal[DataGenerationJobType.SIMPLE_QNA]

        @overload
        def __init__(
                self, 
                *, 
                max_samples: int, 
                model_options: Optional[DataGenerationModelOptions] = ..., 
                question_types: Optional[list[Union[str, SimpleQnAFineTuningQuestionType]]] = ..., 
                train_split: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SimpleQnAFineTuningQuestionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LONG_ANSWER = "long_answer"
        SHORT_ANSWER = "short_answer"


    class azure.ai.projects.models.SimulationSeedDataGenerationJobConfiguration(DataGenerationJobConfiguration, discriminator='simulation_seed'):
        max_samples: int
        model_options: DataGenerationModelOptions
        train_split: float
        type: Literal[DataGenerationJobType.SIMULATION_SEED]

        @overload
        def __init__(
                self, 
                *, 
                max_samples: int, 
                model_options: Optional[DataGenerationModelOptions] = ..., 
                train_split: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SipAddress(TelephonyAddress, discriminator='sip'):
        type: Literal[TelephonyAddressType.SIP]
        value: str

        @overload
        def __init__(
                self, 
                *, 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SipTelephonyBinding(TelephonyBinding, discriminator='sip'):
        allowed_calling_numbers: Optional[list[str]]
        connection_name: str
        id: str
        incoming_call_url: str
        label: str
        phone_number: Optional[str]
        provider: Literal[TelephonyProvider.SIP]

        @overload
        def __init__(
                self, 
                *, 
                allowed_calling_numbers: Optional[list[str]] = ..., 
                connection_name: str, 
                label: Optional[str] = ..., 
                phone_number: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SipTelephonyBindingListItem(TelephonyBindingListItem, discriminator='sip'):
        allowed_calling_numbers: Optional[list[str]]
        connection_name: str
        etag: str
        id: str
        incoming_call_url: str
        label: str
        phone_number: Optional[str]
        provider: Literal[TelephonyProvider.SIP]

        @overload
        def __init__(
                self, 
                *, 
                allowed_calling_numbers: Optional[list[str]] = ..., 
                connection_name: str, 
                id: str, 
                incoming_call_url: str, 
                label: Optional[str] = ..., 
                phone_number: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillDetails(_Model):
        created_at: datetime
        default_version: str
        description: str
        id: str
        latest_version: str
        name: str

        @overload
        def __init__(
                self, 
                *, 
                created_at: datetime, 
                default_version: str, 
                description: str, 
                id: str, 
                latest_version: str, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillInlineContent(_Model):
        allowed_tools: Optional[list[str]]
        compatibility: Optional[str]
        description: str
        instructions: str
        license: Optional[str]
        metadata: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                allowed_tools: Optional[list[str]] = ..., 
                compatibility: Optional[str] = ..., 
                description: str, 
                instructions: str, 
                license: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillOptimizationConfiguration(AgentOptimizationConfigurationBase, discriminator='skill_optimization'):
        context: list[OptimizationContext]
        evaluation_configuration: Optional[SkillOptimizationEvaluationConfiguration]
        training_split_ratio: Optional[float]
        type: Literal[AgentOptimizationConfigurationType.SKILL_OPTIMIZATION]

        @overload
        def __init__(
                self, 
                *, 
                context: list[OptimizationContext], 
                evaluation_configuration: Optional[SkillOptimizationEvaluationConfiguration] = ..., 
                training_split_ratio: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillOptimizationEvaluationConfiguration(_Model):
        evaluation_model: EvaluationModelConfiguration
        evaluator_generation_configuration: Optional[AgentOptimizationEvaluatorGenerationConfiguration]
        evaluators: Optional[list[AgentOptimizationEvaluator]]
        max_concurrent_agent_runs: Optional[int]
        validation_set: Optional[AgentOptimizationTargetCompletionEvaluationSet]

        @overload
        def __init__(
                self, 
                *, 
                evaluation_model: EvaluationModelConfiguration, 
                evaluator_generation_configuration: Optional[AgentOptimizationEvaluatorGenerationConfiguration] = ..., 
                evaluators: Optional[list[AgentOptimizationEvaluator]] = ..., 
                max_concurrent_agent_runs: Optional[int] = ..., 
                validation_set: Optional[AgentOptimizationTargetCompletionEvaluationSet] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillReference(_Model):
        name: str
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillReferenceParam(ContainerSkill, discriminator='skill_reference'):
        skill_id: str
        type: Literal[ContainerSkillType.SKILL_REFERENCE]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                skill_id: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillReferencesOptimizationContext(OptimizationContext, discriminator='skill_references'):
        skill_references: list[AgentOptimizationSkillReference]
        type: Literal[OptimizationContextType.SKILL_REFERENCES]

        @overload
        def __init__(
                self, 
                *, 
                skill_references: list[AgentOptimizationSkillReference]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SkillVersion(_Model):
        created_at: datetime
        description: str
        id: str
        name: str
        skill_id: str
        version: str

        @overload
        def __init__(
                self, 
                *, 
                created_at: datetime, 
                description: str, 
                id: str, 
                name: str, 
                skill_id: str, 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SpecificApplyPatchParam(ToolChoiceParam, discriminator='apply_patch'):
        type: Literal[ToolChoiceParamType.APPLY_PATCH]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SpecificFunctionShellParam(ToolChoiceParam, discriminator='shell'):
        type: Literal[ToolChoiceParamType.SHELL]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SpecificProgrammaticToolCallingParam(ToolChoiceParam, discriminator='programmatic_tool_calling'):
        type: Literal[ToolChoiceParamType.PROGRAMMATIC_TOOL_CALLING]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SteeringPromptOptimizationContext(OptimizationContext, discriminator='steering_prompt'):
        prompt: str
        type: Literal[OptimizationContextType.STEERING_PROMPT]

        @overload
        def __init__(
                self, 
                *, 
                prompt: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.StructuredInputDefinition(_Model):
        default_value: Optional[Any]
        description: Optional[str]
        required: Optional[bool]
        schema: Optional[dict[str, Any]]

        @overload
        def __init__(
                self, 
                *, 
                default_value: Optional[Any] = ..., 
                description: Optional[str] = ..., 
                required: Optional[bool] = ..., 
                schema: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.StructuredOutputDefinition(_Model):
        description: str
        name: str
        schema: dict[str, Any]
        strict: bool

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                name: str, 
                schema: dict[str, Any], 
                strict: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SupervisedFineTuningDataGenerationJob(DataGenerationJob, discriminator='supervised_finetuning_preview'):
        created_at: datetime
        error: ApiError
        finished_at: datetime
        generation_configuration: DataGenerationJobConfiguration
        id: str
        name: str
        output_configuration: Optional[SupervisedFineTuningDataGenerationJobOutputConfiguration]
        result: DataGenerationJobResult
        scenario: Literal[DataGenerationJobScenario.SUPERVISED_FINETUNING_PREVIEW]
        sources: list[DataGenerationJobSource]
        status: Union[str, JobStatus]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                output_configuration: Optional[SupervisedFineTuningDataGenerationJobOutputConfiguration] = ..., 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SupervisedFineTuningDataGenerationJobInputs(DataGenerationJobInputs, discriminator='supervised_finetuning_preview'):
        generation_configuration: DataGenerationJobConfiguration
        name: str
        output_configuration: Optional[SupervisedFineTuningDataGenerationJobOutputConfiguration]
        scenario: Literal[DataGenerationJobScenario.SUPERVISED_FINETUNING_PREVIEW]
        sources: list[DataGenerationJobSource]

        @overload
        def __init__(
                self, 
                *, 
                generation_configuration: DataGenerationJobConfiguration, 
                name: str, 
                output_configuration: Optional[SupervisedFineTuningDataGenerationJobOutputConfiguration] = ..., 
                sources: list[DataGenerationJobSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SupervisedFineTuningDataGenerationJobOutputConfiguration(_Model):
        merge_file_id: Optional[str]
        name: str
        write_mode: Optional[Union[str, DataGenerationJobOutputWriteMode]]

        @overload
        def __init__(
                self, 
                *, 
                merge_file_id: Optional[str] = ..., 
                name: str, 
                write_mode: Optional[Union[str, DataGenerationJobOutputWriteMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SvgParam(_Model):
        model: Optional[str]
        reasoning: Optional[SvgReasoningParam]

        @overload
        def __init__(
                self, 
                *, 
                model: Optional[str] = ..., 
                reasoning: Optional[SvgReasoningParam] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SvgReasoningParam(_Model):
        effort: Optional[Union[str, ReasoningEffortEnum]]

        @overload
        def __init__(
                self, 
                *, 
                effort: Optional[Union[str, ReasoningEffortEnum]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.SyntheticDataGenerationItemGenerationParams(ItemGenerationParams, discriminator='synthetic_data_gen'):
        model_deployment_name: str
        output_dataset_id: Optional[str]
        output_dataset_name: Optional[str]
        prompt: Optional[str]
        samples_count: int
        sources: list[EvalJsonlFileIdSource]
        type: Literal[ItemGenerationParamsType.SYNTHETIC_DATA_GENERATION]

        @overload
        def __init__(
                self, 
                *, 
                model_deployment_name: str, 
                output_dataset_name: Optional[str] = ..., 
                prompt: Optional[str] = ..., 
                samples_count: int, 
                sources: list[EvalJsonlFileIdSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TargetAttribute(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INSTRUCTIONS = "instructions"
        MODEL = "model"
        SKILLS = "skills"
        TOOLS = "tools"


    class azure.ai.projects.models.TargetCompletionEvalRunDataSource(TypedDict, total=False):
        input_messages: Required[InputMessagesItemReference]
        source: Required[Union[SourceFileContent, SourceFileID]]
        target: Required[Union[AzureAIAgentTargetParam, AzureAIModelTargetParam, dict[str, Any]]]
        type: Required[Literal["azure_ai_target_completions"]]


    class azure.ai.projects.models.TargetCompletionItemGenerationParams(ItemGenerationParams, discriminator='target_completion'):
        max_concurrency: Optional[int]
        type: Literal[ItemGenerationParamsType.TARGET_COMPLETION]

        @overload
        def __init__(
                self, 
                *, 
                max_concurrency: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TaxonomyCategory(_Model):
        description: Optional[str]
        id: str
        name: str
        properties: Optional[dict[str, str]]
        risk_category: Union[str, RiskCategory]
        sub_categories: list[TaxonomySubCategory]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                id: str, 
                name: str, 
                properties: Optional[dict[str, str]] = ..., 
                risk_category: Union[str, RiskCategory], 
                sub_categories: list[TaxonomySubCategory]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TaxonomySubCategory(_Model):
        description: Optional[str]
        enabled: bool
        id: str
        name: str
        properties: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                enabled: bool, 
                id: str, 
                name: str, 
                properties: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TeamsAddress(TelephonyAddress, discriminator='teams'):
        type: Literal[TelephonyAddressType.TEAMS]
        value: str

        @overload
        def __init__(
                self, 
                *, 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TeamsPhoneExtensibilityTelephonyBinding(TelephonyBinding, discriminator='teams_phone_extensibility'):
        connection_name: str
        id: str
        incoming_call_url: str
        label: str
        phone_number: Optional[str]
        provider: Literal[TelephonyProvider.TEAMS_PHONE_EXTENSIBILITY]
        resource_account_object_id: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                label: Optional[str] = ..., 
                phone_number: Optional[str] = ..., 
                resource_account_object_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TeamsPhoneExtensibilityTelephonyBindingListItem(TelephonyBindingListItem, discriminator='teams_phone_extensibility'):
        connection_name: str
        etag: str
        id: str
        incoming_call_url: str
        label: str
        phone_number: Optional[str]
        provider: Literal[TelephonyProvider.TEAMS_PHONE_EXTENSIBILITY]
        resource_account_object_id: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                id: str, 
                incoming_call_url: str, 
                label: Optional[str] = ..., 
                phone_number: Optional[str] = ..., 
                resource_account_object_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelemetryConfig(_Model):
        endpoints: list[TelemetryEndpoint]

        @overload
        def __init__(
                self, 
                *, 
                endpoints: list[TelemetryEndpoint]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelemetryDataKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONTAINER_OTEL = "ContainerOtel"
        CONTAINER_STDOUT_STDERR = "ContainerStdoutStderr"
        METRICS = "Metrics"


    class azure.ai.projects.models.TelemetryEndpoint(_Model):
        auth: Optional[TelemetryEndpointAuth]
        data: list[Union[str, TelemetryDataKind]]
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                auth: Optional[TelemetryEndpointAuth] = ..., 
                data: list[Union[str, TelemetryDataKind]], 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelemetryEndpointAuth(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelemetryEndpointAuthType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HEADER = "header"


    class azure.ai.projects.models.TelemetryEndpointKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        OTLP = "OTLP"


    class azure.ai.projects.models.TelemetryTransportProtocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GRPC = "Grpc"
        HTTP = "Http"


    class azure.ai.projects.models.TelephonyAddress(_Model):
        type: str
        value: str

        @overload
        def __init__(
                self, 
                *, 
                type: str, 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyAddressType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PHONE_NUMBER = "phone_number"
        SIP = "sip"
        TEAMS = "teams"


    class azure.ai.projects.models.TelephonyBinding(_Model):
        connection_name: str
        id: str
        incoming_call_url: str
        label: Optional[str]
        provider: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                label: Optional[str] = ..., 
                provider: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyBindingListItem(_Model):
        connection_name: str
        etag: str
        id: str
        incoming_call_url: str
        label: Optional[str]
        provider: str

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                id: str, 
                incoming_call_url: str, 
                label: Optional[str] = ..., 
                provider: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallDurationBasis(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANSWERED = "answered"
        RECEIVED = "received"


    class azure.ai.projects.models.TelephonyCallEndReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADMISSION_CHECK_FAILED = "admission_check_failed"
        ADMISSION_REJECTED = "admission_rejected"
        AGENT_SESSION_CONNECT_FAILED = "agent_session_connect_failed"
        ANSWER_FAILED = "answer_failed"
        BINDING_NOT_FOUND = "binding_not_found"
        BINDING_SUSPENDED = "binding_suspended"
        BRIDGE_CANCELLED = "bridge_cancelled"
        BRIDGE_FAILED = "bridge_failed"
        CREDENTIAL_RESOLUTION_FAILED = "credential_resolution_failed"
        ENDPOINT_RESOLUTION_FAILED = "endpoint_resolution_failed"
        INGRESS_SETUP_FAILED = "ingress_setup_failed"
        INVALID_BINDING_CONFIGURATION = "invalid_binding_configuration"
        INVALID_WEBHOOK_PAYLOAD = "invalid_webhook_payload"
        LIVE_CALL_CONFLICT = "live_call_conflict"
        LIVE_CALL_PERSISTENCE_FAILED = "live_call_persistence_failed"
        MANAGED_HANGUP = "managed_hangup"
        MANAGED_TRANSFER = "managed_transfer"
        MANAGE_HANGUP_FAILED = "manage_hangup_failed"
        MANAGE_TRANSFER_FAILED = "manage_transfer_failed"
        MEDIA_STREAM_ENDED = "media_stream_ended"
        PROVIDER_BUSY = "provider_busy"
        PROVIDER_CANCELLED = "provider_cancelled"
        PROVIDER_DISCONNECTED = "provider_disconnected"
        PROVIDER_FAILED = "provider_failed"
        PROVIDER_NO_ANSWER = "provider_no_answer"
        PROVIDER_RESOURCE_MISMATCH = "provider_resource_mismatch"
        PROVIDER_STREAM_ERROR = "provider_stream_error"
        PROVIDER_STREAM_STOPPED = "provider_stream_stopped"
        ROUTE_AGENT_MISMATCH = "route_agent_mismatch"
        WEBHOOK_VALIDATION_FAILED = "webhook_validation_failed"


    class azure.ai.projects.models.TelephonyCallJob(_Model):
        agent_name: str
        attempt_count: int
        campaign_name: Optional[str]
        cancellation: Optional[TelephonyCallJobCancellation]
        connection_name: str
        created_at: datetime
        destination: TelephonyAddress
        id: str
        next_attempt_at: Optional[datetime]
        purpose: Optional[str]
        retry_policy: TelephonyOutboundRetryPolicy
        revision: int
        schedule: Optional[TelephonyCallJobSchedule]
        source: TelephonyAddress
        status: Union[str, TelephonyCallJobStatus]
        structured_inputs: Optional[dict[str, Any]]
        terminal_reason: Optional[Union[str, TelephonyCallJobTerminalReason]]
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                destination: TelephonyAddress, 
                purpose: Optional[str] = ..., 
                retry_policy: TelephonyOutboundRetryPolicy, 
                schedule: Optional[TelephonyCallJobSchedule] = ..., 
                source: TelephonyAddress, 
                structured_inputs: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallJobCancellation(_Model):
        mode: str
        requested_at: datetime
        requested_by: str
        revision: int

        @overload
        def __init__(
                self, 
                *, 
                mode: str, 
                requested_at: datetime, 
                requested_by: str, 
                revision: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallJobCreate(_Model):
        connection_name: str
        destination: TelephonyAddress
        purpose: Optional[str]
        retry_policy: Optional[TelephonyOutboundRetryPolicy]
        schedule: Optional[TelephonyCallJobSchedule]
        source: TelephonyAddress
        structured_inputs: Optional[dict[str, Any]]

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                destination: TelephonyAddress, 
                purpose: Optional[str] = ..., 
                retry_policy: Optional[TelephonyOutboundRetryPolicy] = ..., 
                schedule: Optional[TelephonyCallJobSchedule] = ..., 
                source: TelephonyAddress, 
                structured_inputs: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallJobSchedule(_Model):
        expires_at: Optional[datetime]
        not_before: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                expires_at: Optional[datetime] = ..., 
                not_before: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallJobStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "accepted"
        BLOCKED = "blocked"
        CANCELLATION_REQUESTED = "cancellation_requested"
        CANCELLED = "cancelled"
        COMPLETED = "completed"
        DISPATCHING = "dispatching"
        EXPIRED = "expired"
        FAILED = "failed"
        IN_PROGRESS = "in_progress"
        QUEUED = "queued"
        WAITING_FOR_RETRY = "waiting_for_retry"
        WAITING_FOR_SCHEDULE = "waiting_for_schedule"


    class azure.ai.projects.models.TelephonyCallJobTerminalReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANSWER_FAILED = "answer_failed"
        BRIDGE_CANCELLED = "bridge_cancelled"
        BRIDGE_FAILED = "bridge_failed"
        CAMPAIGN_CANCELLED = "campaign_cancelled"
        CAMPAIGN_COMPLETED = "campaign_completed"
        CAMPAIGN_FAILED = "campaign_failed"
        CAMPAIGN_NOT_FOUND = "campaign_not_found"
        CANCELLATION_RECONCILIATION_TIMEOUT = "cancellation_reconciliation_timeout"
        CONNECTION_PROJECT_MISMATCH = "connection_project_mismatch"
        NO_ANSWER = "no_answer"
        NO_ANSWER_TIMEOUT = "no_answer_timeout"
        ORIGINATION_FENCE_NOT_RECORDED = "origination_fence_not_recorded"
        ORIGINATION_RECONCILIATION_TIMEOUT = "origination_reconciliation_timeout"
        OUTBOUND_CONNECTION_CHANGED = "outbound_connection_changed"
        OUTBOUND_CONNECTION_UNAVAILABLE = "outbound_connection_unavailable"
        PROVIDER_CALLBACK_TIMEOUT_CANCELLATION_RECONCILIATION_TIMEOUT = "provider_callback_timeout_cancellation_reconciliation_timeout"
        TELEPHONY_BINDING_CHANGED = "telephony_binding_changed"
        TELEPHONY_BINDING_INACTIVE = "telephony_binding_inactive"
        TELEPHONY_BINDING_INVALID = "telephony_binding_invalid"
        TELEPHONY_BINDING_NOT_FOUND = "telephony_binding_not_found"
        VOICE_SESSION_CONFIGURATION_INVALID = "voice_session_configuration_invalid"


    class azure.ai.projects.models.TelephonyCallLifecycleEvent(_Model):
        name: Union[str, TelephonyCallLifecycleEventName]
        observed_at: datetime
        occurred_at: Optional[datetime]
        outcome: Union[str, TelephonyCallLifecycleEventOutcome]
        provider_event_id: Optional[str]
        provider_sequence: Optional[int]
        provider_status_code: Optional[int]
        provider_sub_code: Optional[int]
        reason: Optional[Union[str, TelephonyCallLifecycleEventReason]]
        sequence: int
        source: Union[str, TelephonyCallLifecycleEventSource]
        timestamp_source: Union[str, TelephonyCallTimestampSource]

        @overload
        def __init__(
                self, 
                *, 
                name: Union[str, TelephonyCallLifecycleEventName], 
                observed_at: datetime, 
                occurred_at: Optional[datetime] = ..., 
                outcome: Union[str, TelephonyCallLifecycleEventOutcome], 
                provider_event_id: Optional[str] = ..., 
                provider_sequence: Optional[int] = ..., 
                provider_status_code: Optional[int] = ..., 
                provider_sub_code: Optional[int] = ..., 
                reason: Optional[Union[str, TelephonyCallLifecycleEventReason]] = ..., 
                source: Union[str, TelephonyCallLifecycleEventSource], 
                timestamp_source: Union[str, TelephonyCallTimestampSource]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallLifecycleEventName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_SESSION_CONNECT = "telephony.agent_session.connect"
        BINDING_RESOLVE = "telephony.binding.resolve"
        CALL_DISCONNECT = "telephony.call.disconnect"
        CALL_HANGUP = "telephony.call.hangup"
        CALL_TRANSFER = "telephony.call.transfer"
        FIRST_AGENT_AUDIO = "telephony.media.first_agent_audio"
        FIRST_CALLER_AUDIO = "telephony.media.first_caller_audio"
        MEDIA_CONNECT = "telephony.media.connect"
        PROVIDER_ANSWER = "telephony.provider.answer"
        WEBHOOK_RECEIVED = "telephony.webhook.received"
        WEBHOOK_VALIDATION = "telephony.webhook.validation"


    class azure.ai.projects.models.TelephonyCallLifecycleEventOutcome(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELLED = "cancelled"
        FAILED = "failed"
        OBSERVED = "observed"
        REJECTED = "rejected"
        STARTED = "started"
        SUCCEEDED = "succeeded"


    class azure.ai.projects.models.TelephonyCallLifecycleEventReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADMISSION_CHECK_FAILED = "admission_check_failed"
        ADMISSION_REJECTED = "admission_rejected"
        AGENT_SESSION_CONNECT_FAILED = "agent_session_connect_failed"
        ANSWER_FAILED = "answer_failed"
        BINDING_NOT_FOUND = "binding_not_found"
        BINDING_SUSPENDED = "binding_suspended"
        BRIDGE_CANCELLED = "bridge_cancelled"
        BRIDGE_FAILED = "bridge_failed"
        CREDENTIAL_RESOLUTION_FAILED = "credential_resolution_failed"
        ENDPOINT_RESOLUTION_FAILED = "endpoint_resolution_failed"
        INGRESS_SETUP_FAILED = "ingress_setup_failed"
        INVALID_BINDING_CONFIGURATION = "invalid_binding_configuration"
        INVALID_WEBHOOK_PAYLOAD = "invalid_webhook_payload"
        LIVE_CALL_CONFLICT = "live_call_conflict"
        LIVE_CALL_PERSISTENCE_FAILED = "live_call_persistence_failed"
        MANAGED_HANGUP = "managed_hangup"
        MANAGED_TRANSFER = "managed_transfer"
        MANAGE_HANGUP_FAILED = "manage_hangup_failed"
        MANAGE_TRANSFER_FAILED = "manage_transfer_failed"
        MEDIA_STREAM_ENDED = "media_stream_ended"
        PROVIDER_BUSY = "provider_busy"
        PROVIDER_CANCELLED = "provider_cancelled"
        PROVIDER_DISCONNECTED = "provider_disconnected"
        PROVIDER_FAILED = "provider_failed"
        PROVIDER_NO_ANSWER = "provider_no_answer"
        PROVIDER_RESOURCE_MISMATCH = "provider_resource_mismatch"
        PROVIDER_STREAM_ERROR = "provider_stream_error"
        PROVIDER_STREAM_STOPPED = "provider_stream_stopped"
        ROUTE_AGENT_MISMATCH = "route_agent_mismatch"
        WEBHOOK_VALIDATION_FAILED = "webhook_validation_failed"


    class azure.ai.projects.models.TelephonyCallLifecycleEventSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GATEWAY = "gateway"
        TEAMS_PHONE_EXTENSIBILITY = "teams_phone_extensibility"
        TWILIO = "twilio"
        VOICE_AGENT = "voice_agent"


    class azure.ai.projects.models.TelephonyCallPhase(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADMITTED = "admitted"
        AGENT_SESSION_READY = "agent_session_ready"
        ANSWERED = "answered"
        ANSWERING = "answering"
        BRIDGING = "bridging"
        COMPLETED = "completed"
        FAILED = "failed"
        MANAGING = "managing"
        MEDIA_CONNECTED = "media_connected"
        RECEIVED = "received"
        REJECTED = "rejected"
        VALIDATED = "validated"


    class azure.ai.projects.models.TelephonyCallRecord(_Model):
        agent_session_ready_at: Optional[datetime]
        answered_at: Optional[datetime]
        caller_number: Optional[str]
        duration_ms: Optional[timedelta]
        end_reason: Optional[Union[str, TelephonyCallEndReason]]
        ended_at: Optional[datetime]
        events: list[TelephonyCallLifecycleEvent]
        events_truncated: bool
        id: str
        media_connected_at: Optional[datetime]
        phase: Union[str, TelephonyCallPhase]
        provider: Union[str, TelephonyProvider]
        provider_call_id: Optional[str]
        provider_message: Optional[str]
        provider_number: Optional[str]
        provider_status_code: Optional[int]
        provider_sub_code: Optional[int]
        started_at: datetime
        status: Union[str, TelephonyCallStatus]
        timing: TelephonyCallTiming
        trace: Optional[TelephonyCallTrace]

        @overload
        def __init__(
                self, 
                *, 
                agent_session_ready_at: Optional[datetime] = ..., 
                answered_at: Optional[datetime] = ..., 
                caller_number: Optional[str] = ..., 
                duration_ms: Optional[timedelta] = ..., 
                end_reason: Optional[Union[str, TelephonyCallEndReason]] = ..., 
                ended_at: Optional[datetime] = ..., 
                events: list[TelephonyCallLifecycleEvent], 
                events_truncated: bool, 
                id: str, 
                media_connected_at: Optional[datetime] = ..., 
                phase: Union[str, TelephonyCallPhase], 
                provider: Union[str, TelephonyProvider], 
                provider_call_id: Optional[str] = ..., 
                provider_message: Optional[str] = ..., 
                provider_number: Optional[str] = ..., 
                provider_status_code: Optional[int] = ..., 
                provider_sub_code: Optional[int] = ..., 
                started_at: datetime, 
                status: Union[str, TelephonyCallStatus], 
                timing: TelephonyCallTiming, 
                trace: Optional[TelephonyCallTrace] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FAILED = "failed"
        IN_PROGRESS = "in_progress"
        SUCCESS = "success"


    class azure.ai.projects.models.TelephonyCallSummary(_Model):
        agent_session_ready_at: Optional[datetime]
        answered_at: Optional[datetime]
        caller_number: Optional[str]
        duration_ms: Optional[timedelta]
        end_reason: Optional[Union[str, TelephonyCallEndReason]]
        ended_at: Optional[datetime]
        id: str
        media_connected_at: Optional[datetime]
        phase: Union[str, TelephonyCallPhase]
        provider: Union[str, TelephonyProvider]
        provider_call_id: Optional[str]
        provider_message: Optional[str]
        provider_number: Optional[str]
        provider_status_code: Optional[int]
        provider_sub_code: Optional[int]
        started_at: datetime
        status: Union[str, TelephonyCallStatus]

        @overload
        def __init__(
                self, 
                *, 
                agent_session_ready_at: Optional[datetime] = ..., 
                answered_at: Optional[datetime] = ..., 
                caller_number: Optional[str] = ..., 
                duration_ms: Optional[timedelta] = ..., 
                end_reason: Optional[Union[str, TelephonyCallEndReason]] = ..., 
                ended_at: Optional[datetime] = ..., 
                id: str, 
                media_connected_at: Optional[datetime] = ..., 
                phase: Union[str, TelephonyCallPhase], 
                provider: Union[str, TelephonyProvider], 
                provider_call_id: Optional[str] = ..., 
                provider_message: Optional[str] = ..., 
                provider_number: Optional[str] = ..., 
                provider_status_code: Optional[int] = ..., 
                provider_sub_code: Optional[int] = ..., 
                started_at: datetime, 
                status: Union[str, TelephonyCallStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallTimestampSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DERIVED = "derived"
        GATEWAY = "gateway"
        PROVIDER = "provider"


    class azure.ai.projects.models.TelephonyCallTiming(_Model):
        admitted_at: Optional[datetime]
        agent_session_ready_at: Optional[datetime]
        answer_requested_at: Optional[datetime]
        answered_at: Optional[datetime]
        duration_basis: Optional[Union[str, TelephonyCallDurationBasis]]
        ended_at: Optional[datetime]
        first_agent_audio_at: Optional[datetime]
        first_caller_audio_at: Optional[datetime]
        media_connected_at: Optional[datetime]
        received_at: Optional[datetime]
        timestamp_source: Union[str, TelephonyCallTimestampSource]
        validated_at: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                admitted_at: Optional[datetime] = ..., 
                agent_session_ready_at: Optional[datetime] = ..., 
                answer_requested_at: Optional[datetime] = ..., 
                answered_at: Optional[datetime] = ..., 
                duration_basis: Optional[Union[str, TelephonyCallDurationBasis]] = ..., 
                ended_at: Optional[datetime] = ..., 
                first_agent_audio_at: Optional[datetime] = ..., 
                first_caller_audio_at: Optional[datetime] = ..., 
                media_connected_at: Optional[datetime] = ..., 
                received_at: Optional[datetime] = ..., 
                timestamp_source: Union[str, TelephonyCallTimestampSource], 
                validated_at: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallTrace(_Model):
        conversation_id: Optional[str]
        mode: Optional[Union[str, TelephonyCallTraceMode]]
        root_span_id: Optional[str]
        status: Union[str, TelephonyCallTraceStatus]
        trace_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                conversation_id: Optional[str] = ..., 
                mode: Optional[Union[str, TelephonyCallTraceMode]] = ..., 
                root_span_id: Optional[str] = ..., 
                status: Union[str, TelephonyCallTraceStatus], 
                trace_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCallTraceMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LIVE = "live"
        POST_CALL = "post_call"


    class azure.ai.projects.models.TelephonyCallTraceStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVAILABLE = "available"
        EMITTING = "emitting"
        FAILED = "failed"
        NOT_APPLICABLE = "not_applicable"
        NOT_RECORDED = "not_recorded"
        PENDING = "pending"


    class azure.ai.projects.models.TelephonyCampaign(_Model):
        connection_name: str
        created_at: datetime
        error: Optional[ApiError]
        etag: str
        finished_at: Optional[datetime]
        locked_agent_version: Optional[str]
        name: str
        operation_id: str
        progress: TelephonyCampaignProgress
        recipient_dataset: Optional[TelephonyCampaignDatasetReference]
        recipients: Optional[list[TelephonyRecipient]]
        retry_policy: Optional[TelephonyOutboundRetryPolicy]
        schedule: Optional[TelephonyCampaignSchedule]
        source: TelephonyAddress
        status: Union[str, TelephonyCampaignStatus]
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                recipient_dataset: Optional[TelephonyCampaignDatasetReference] = ..., 
                recipients: Optional[list[TelephonyRecipient]] = ..., 
                retry_policy: Optional[TelephonyOutboundRetryPolicy] = ..., 
                schedule: Optional[TelephonyCampaignSchedule] = ..., 
                source: TelephonyAddress
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCampaignDatasetReference(_Model):
        name: str
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCampaignOperation(_Model):
        created_at: datetime
        error: Optional[ApiError]
        finished_at: Optional[datetime]
        id: str
        kind: Union[str, TelephonyCampaignOperationKind]
        status: Union[str, JobStatus]


    class azure.ai.projects.models.TelephonyCampaignOperationKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCEL = "cancel"
        DELETE = "delete"
        VALIDATION = "validation"


    class azure.ai.projects.models.TelephonyCampaignProgress(_Model):
        active: int
        cancelled: int
        completed: int
        expired: int
        failed: int
        pending: int
        total_recipients: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                active: int, 
                cancelled: int, 
                completed: int, 
                expired: int, 
                failed: int, 
                pending: int, 
                total_recipients: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCampaignSchedule(_Model):
        expires_at: Optional[datetime]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                expires_at: Optional[datetime] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyCampaignScheduleType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMMEDIATE = "immediate"
        RECIPIENT = "recipient"
        SCHEDULED = "scheduled"


    class azure.ai.projects.models.TelephonyCampaignStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELLED = "cancelled"
        CANCELLING = "cancelling"
        COMPLETED = "completed"
        DELETING = "deleting"
        FAILED = "failed"
        RUNNING = "running"
        VALIDATING = "validating"


    class azure.ai.projects.models.TelephonyCampaignValidationError(_Model):
        error: ApiError
        row_number: int

        @overload
        def __init__(
                self, 
                *, 
                error: ApiError, 
                row_number: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyOutboundRetryPolicy(_Model):
        max_attempts: Optional[int]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                max_attempts: Optional[int] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyOutboundRetryPolicyType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FIXED_INTERVAL = "fixed_interval"


    class azure.ai.projects.models.TelephonyProvider(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SIP = "sip"
        TEAMS_PHONE_EXTENSIBILITY = "teams_phone_extensibility"
        TWILIO = "twilio"


    class azure.ai.projects.models.TelephonyRecipient(_Model):
        destination: TelephonyAddress
        scheduled_at: Optional[datetime]
        structured_inputs: Optional[dict[str, Any]]

        @overload
        def __init__(
                self, 
                *, 
                destination: TelephonyAddress, 
                scheduled_at: Optional[datetime] = ..., 
                structured_inputs: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyTransferTarget(_Model):
        description: str
        destination: TelephonyAddress
        name: str

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                destination: TelephonyAddress, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TelephonyTransferTargets(_Model):
        transfer_targets: list[TelephonyTransferTarget]

        @overload
        def __init__(
                self, 
                *, 
                transfer_targets: list[TelephonyTransferTarget]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TensorFlowDistribution(DistributionConfiguration, discriminator='TensorFlow'):
        distribution_type: Literal["TensorFlow"]
        parameter_server_count: Optional[int]
        worker_count: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                parameter_server_count: Optional[int] = ..., 
                worker_count: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TestingCriterionAzureAIEvaluator(TypedDict, total=False):
        key "data_mapping": Dict[str, str]
        key "evaluator_version": str
        key "initialization_parameters": Dict[str, Any]
        evaluator_name: Required[str]
        name: Required[str]
        type: Required[Literal["azure_ai_evaluator"]]


    class azure.ai.projects.models.TextResponseFormat(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TextResponseFormatConfigurationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        JSON_OBJECT = "json_object"
        JSON_SCHEMA = "json_schema"
        TEXT = "text"


    class azure.ai.projects.models.TextResponseFormatJsonObject(TextResponseFormat, discriminator='json_object'):
        type: Literal[TextResponseFormatConfigurationType.JSON_OBJECT]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TextResponseFormatJsonSchema(TextResponseFormat, discriminator='json_schema'):
        description: Optional[str]
        name: str
        schema: dict[str, Any]
        strict: Optional[bool]
        type: Literal[TextResponseFormatConfigurationType.JSON_SCHEMA]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                schema: dict[str, Any], 
                strict: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TextResponseFormatText(TextResponseFormat, discriminator='text'):
        type: Literal[TextResponseFormatConfigurationType.TEXT]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TimerRoutineTrigger(RoutineTrigger, discriminator='timer'):
        at: Optional[datetime]
        type: Literal[RoutineTriggerType.TIMER]

        @overload
        def __init__(
                self, 
                *, 
                at: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.Tool(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceAllowed(ToolChoiceParam, discriminator='allowed_tools'):
        mode: Literal["auto", "required"]
        tools: list[dict[str, Any]]
        type: Literal[ToolChoiceParamType.ALLOWED_TOOLS]

        @overload
        def __init__(
                self, 
                *, 
                mode: Literal["auto", "required"], 
                tools: list[dict[str, Any]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceCodeInterpreter(ToolChoiceParam, discriminator='code_interpreter'):
        type: Literal[ToolChoiceParamType.CODE_INTERPRETER]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceComputer(ToolChoiceParam, discriminator='computer'):
        type: Literal[ToolChoiceParamType.COMPUTER]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceComputerUse(ToolChoiceParam, discriminator='computer_use'):
        type: Literal[ToolChoiceParamType.COMPUTER_USE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceComputerUsePreview(ToolChoiceParam, discriminator='computer_use_preview'):
        type: Literal[ToolChoiceParamType.COMPUTER_USE_PREVIEW]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceCustom(ToolChoiceParam, discriminator='custom'):
        name: str
        type: Literal[ToolChoiceParamType.CUSTOM]

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceFileSearch(ToolChoiceParam, discriminator='file_search'):
        type: Literal[ToolChoiceParamType.FILE_SEARCH]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceFunction(ToolChoiceParam, discriminator='function'):
        name: str
        type: Literal[ToolChoiceParamType.FUNCTION]

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceImageGeneration(ToolChoiceParam, discriminator='image_generation'):
        type: Literal[ToolChoiceParamType.IMAGE_GENERATION]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceMCP(ToolChoiceParam, discriminator='mcp'):
        name: Optional[str]
        server_label: str
        type: Literal[ToolChoiceParamType.MCP]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                server_label: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        NONE = "none"
        REQUIRED = "required"


    class azure.ai.projects.models.ToolChoiceParam(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceParamType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALLOWED_TOOLS = "allowed_tools"
        APPLY_PATCH = "apply_patch"
        CODE_INTERPRETER = "code_interpreter"
        COMPUTER = "computer"
        COMPUTER_USE = "computer_use"
        COMPUTER_USE_PREVIEW = "computer_use_preview"
        CUSTOM = "custom"
        FILE_SEARCH = "file_search"
        FUNCTION = "function"
        IMAGE_GENERATION = "image_generation"
        MCP = "mcp"
        PROGRAMMATIC_TOOL_CALLING = "programmatic_tool_calling"
        SHELL = "shell"
        WEB_SEARCH_PREVIEW = "web_search_preview"
        WEB_SEARCH_PREVIEW_2025_03_11 = "web_search_preview_2025_03_11"


    class azure.ai.projects.models.ToolChoiceWebSearchPreview(ToolChoiceParam, discriminator='web_search_preview'):
        type: Literal[ToolChoiceParamType.WEB_SEARCH_PREVIEW]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolChoiceWebSearchPreview20250311(ToolChoiceParam, discriminator='web_search_preview_2025_03_11'):
        type: Literal[ToolChoiceParamType.WEB_SEARCH_PREVIEW_2025_03_11]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolConfig(_Model):
        additional_search_text: Optional[str]
        pin: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                additional_search_text: Optional[str] = ..., 
                pin: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolDescription(_Model):
        description: Optional[str]
        name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolDescriptionParam(TypedDict, total=False):
        key "description": str
        key "name": str


    class azure.ai.projects.models.ToolProjectConnection(_Model):
        project_connection_id: str

        @overload
        def __init__(
                self, 
                *, 
                project_connection_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolSearchExecutionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT = "client"
        SERVER = "server"


    class azure.ai.projects.models.ToolSearchToolParam(Tool, discriminator='tool_search'):
        description: Optional[str]
        execution: Optional[Union[str, ToolSearchExecutionType]]
        parameters: Optional[EmptyModelParam]
        type: Literal[ToolType.TOOL_SEARCH]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                execution: Optional[Union[str, ToolSearchExecutionType]] = ..., 
                parameters: Optional[EmptyModelParam] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolSearchToolboxTool(ToolboxTool, discriminator='toolbox_search'):
        description: str
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.TOOLBOX_SEARCH]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        A2A_PREVIEW = "a2a_preview"
        A2_A = "a2a"
        APPLY_PATCH = "apply_patch"
        AZURE_AI_SEARCH = "azure_ai_search"
        AZURE_FUNCTION = "azure_function"
        BING_CUSTOM_SEARCH_PREVIEW = "bing_custom_search_preview"
        BING_GROUNDING = "bing_grounding"
        BROWSER_AUTOMATION = "browser_automation"
        BROWSER_AUTOMATION_PREVIEW = "browser_automation_preview"
        CAPTURE_STRUCTURED_OUTPUTS = "capture_structured_outputs"
        CODE_INTERPRETER = "code_interpreter"
        COMPUTER = "computer"
        COMPUTER_USE_PREVIEW = "computer_use_preview"
        CUSTOM = "custom"
        FABRIC_DATAAGENT_PREVIEW = "fabric_dataagent_preview"
        FABRIC_IQ_PREVIEW = "fabric_iq_preview"
        FILE_SEARCH = "file_search"
        FUNCTION = "function"
        GITHUB_COPILOT_TOOLSET_PREVIEW = "github_copilot_toolset_preview"
        IMAGE_GENERATION = "image_generation"
        LOCAL_SHELL = "local_shell"
        MCP = "mcp"
        MEMORY_SEARCH_PREVIEW = "memory_search_preview"
        MICROSOFT_COPILOT_TOOLSET_PREVIEW = "microsoft_copilot_toolset_preview"
        NAMESPACE = "namespace"
        OPENAPI = "openapi"
        PROGRAMMATIC_TOOL_CALLING = "programmatic_tool_calling"
        SHAREPOINT_GROUNDING_PREVIEW = "sharepoint_grounding_preview"
        SHELL = "shell"
        TOOLBOX_SEARCH_PREVIEW = "toolbox_search_preview"
        TOOL_SEARCH = "tool_search"
        WEB_IQ_PREVIEW = "web_iq_preview"
        WEB_SEARCH = "web_search"
        WEB_SEARCH_PREVIEW = "web_search_preview"
        WORK_IQ_PREVIEW = "work_iq_preview"


    class azure.ai.projects.models.ToolUseFineTuningDataGenerationJobConfiguration(DataGenerationJobConfiguration, discriminator='tool_use'):
        max_samples: int
        model_options: DataGenerationModelOptions
        train_split: float
        type: Literal[DataGenerationJobType.TOOL_USE]

        @overload
        def __init__(
                self, 
                *, 
                max_samples: int, 
                model_options: Optional[DataGenerationModelOptions] = ..., 
                train_split: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxObject(_Model):
        default_version: str
        id: str
        name: str
        updated_at: datetime
        versions: ToolboxVersions

        @overload
        def __init__(
                self, 
                *, 
                default_version: str, 
                id: str, 
                name: str, 
                updated_at: datetime, 
                versions: ToolboxVersions
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxPolicies(_Model):
        rai_config: Optional[RaiConfig]

        @overload
        def __init__(
                self, 
                *, 
                rai_config: Optional[RaiConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxSearchPreviewToolboxTool(ToolboxTool, discriminator='toolbox_search_preview'):
        description: str
        name: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.TOOLBOX_SEARCH_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxShellContainerAutoEnvironment(ToolboxShellEnvironment, discriminator='container_auto'):
        file_ids: Optional[list[str]]
        memory_limit: Optional[Union[str, ContainerMemoryLimit]]
        network_policy: Optional[ToolboxShellNetworkPolicy]
        skills: Optional[list[ContainerSkill]]
        type: Literal["container_auto"]

        @overload
        def __init__(
                self, 
                *, 
                file_ids: Optional[list[str]] = ..., 
                memory_limit: Optional[Union[str, ContainerMemoryLimit]] = ..., 
                network_policy: Optional[ToolboxShellNetworkPolicy] = ..., 
                skills: Optional[list[ContainerSkill]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxShellContainerReferenceEnvironment(ToolboxShellEnvironment, discriminator='container_reference'):
        container_id: str
        type: Literal["container_reference"]

        @overload
        def __init__(
                self, 
                *, 
                container_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxShellEnvironment(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxShellNetworkPolicy(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxShellNetworkPolicyDisabled(ToolboxShellNetworkPolicy, discriminator='disabled'):
        type: Literal["disabled"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxSkill(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxSkillReference(ToolboxSkill, discriminator='skill_reference'):
        name: str
        type: Literal["skill_reference"]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxTool(_Model):
        description: Optional[str]
        name: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxToolType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        A2A_PREVIEW = "a2a_preview"
        A2_A = "a2a"
        AZURE_AI_SEARCH = "azure_ai_search"
        BROWSER_AUTOMATION = "browser_automation"
        BROWSER_AUTOMATION_PREVIEW = "browser_automation_preview"
        CODE_INTERPRETER = "code_interpreter"
        FABRIC_IQ_PREVIEW = "fabric_iq_preview"
        FILE_SEARCH = "file_search"
        MCP = "mcp"
        OPENAPI = "openapi"
        REMINDER_PREVIEW = "reminder_preview"
        SHELL = "shell"
        TOOLBOX_SEARCH = "toolbox_search"
        TOOLBOX_SEARCH_PREVIEW = "toolbox_search_preview"
        WEB_IQ_PREVIEW = "web_iq_preview"
        WEB_SEARCH = "web_search"
        WORK_IQ_PREVIEW = "work_iq_preview"


    class azure.ai.projects.models.ToolboxVersionObject(_Model):
        created_at: datetime
        description: Optional[str]
        id: str
        metadata: dict[str, str]
        name: str
        policies: Optional[ToolboxPolicies]
        skills: Optional[list[ToolboxSkill]]
        tools: list[ToolboxTool]
        version: str

        @overload
        def __init__(
                self, 
                *, 
                created_at: datetime, 
                description: Optional[str] = ..., 
                id: str, 
                metadata: dict[str, str], 
                name: str, 
                policies: Optional[ToolboxPolicies] = ..., 
                skills: Optional[list[ToolboxSkill]] = ..., 
                tools: list[ToolboxTool], 
                version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.ToolboxVersions(_Model):
        latest: ToolboxVersionObject

        @overload
        def __init__(
                self, 
                *, 
                latest: ToolboxVersionObject
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TraceEvaluationRuleAction(EvaluationRuleAction, discriminator='traceEvaluation'):
        eval_id: str
        evaluation_level: Optional[Union[str, EvaluationLevel]]
        source: TraceEvaluationSource
        type: Literal[EvaluationRuleActionType.TRACE_EVALUATION]

        @overload
        def __init__(
                self, 
                *, 
                eval_id: str, 
                evaluation_level: Optional[Union[str, EvaluationLevel]] = ..., 
                source: TraceEvaluationSource
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TraceIdTraceSource(TraceSource, discriminator='trace_id_source'):
        trace_ids: list[str]
        type: Literal[TraceSourceType.TRACE_ID_SOURCE]

        @overload
        def __init__(
                self, 
                *, 
                trace_ids: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TraceSource(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TraceSourceEvalRunDataSource(EvalRunDataSource, discriminator='azure_ai_trace_data_source'):
        trace_source: Optional[TraceSource]
        type: Literal["azure_ai_trace_data_source"]

        @overload
        def __init__(
                self, 
                *, 
                trace_source: Optional[TraceSource] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TraceSourcePreviewEvalRunDataSource(EvalRunDataSource, discriminator='azure_ai_trace_data_source_preview'):
        trace_source: Optional[TraceSource]
        type: Literal["azure_ai_trace_data_source_preview"]

        @overload
        def __init__(
                self, 
                *, 
                trace_source: Optional[TraceSource] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TraceSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_FILTER = "agent_filter"
        CONVERSATION_ID_SOURCE = "conversation_id_source"
        TRACE_ID_SOURCE = "trace_id_source"


    class azure.ai.projects.models.TracesDataGenerationJobConfiguration(DataGenerationJobConfiguration, discriminator='traces'):
        generate_test_case_rubric: Optional[bool]
        max_samples: Optional[int]
        model_options: DataGenerationModelOptions
        redact_private_content: Optional[bool]
        train_split: float
        type: Literal[DataGenerationJobType.TRACES]

        @overload
        def __init__(
                self, 
                *, 
                generate_test_case_rubric: Optional[bool] = ..., 
                max_samples: Optional[int] = ..., 
                model_options: Optional[DataGenerationModelOptions] = ..., 
                redact_private_content: Optional[bool] = ..., 
                train_split: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TracesDataGenerationJobSource(DataGenerationJobSource, discriminator='traces'):
        agent_id: Optional[str]
        agent_name: Optional[str]
        agent_version: Optional[str]
        description: str
        end_time: Optional[datetime]
        start_time: datetime
        trace_ids: Optional[list[str]]
        type: Literal[DataGenerationJobSourceType.TRACES]

        @overload
        def __init__(
                self, 
                *, 
                agent_id: Optional[str] = ..., 
                agent_name: Optional[str] = ..., 
                agent_version: Optional[str] = ..., 
                description: Optional[str] = ..., 
                end_time: Optional[datetime] = ..., 
                start_time: datetime, 
                trace_ids: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TracesEvalRunDataSource(EvalRunDataSource, discriminator='azure_ai_traces'):
        agent_id: Optional[str]
        agent_name: Optional[str]
        conversation_ids: Optional[list[str]]
        end_time: Optional[datetime]
        ingestion_delay_seconds: Optional[timedelta]
        lookback_hours: Optional[int]
        max_traces: Optional[int]
        trace_ids: Optional[list[str]]
        type: Literal["azure_ai_traces"]

        @overload
        def __init__(
                self, 
                *, 
                agent_id: Optional[str] = ..., 
                agent_name: Optional[str] = ..., 
                conversation_ids: Optional[list[str]] = ..., 
                end_time: Optional[datetime] = ..., 
                ingestion_delay_seconds: Optional[timedelta] = ..., 
                lookback_hours: Optional[int] = ..., 
                max_traces: Optional[int] = ..., 
                trace_ids: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TracesEvaluatorGenerationJobSource(EvaluatorGenerationJobSource, discriminator='traces'):
        agent_id: Optional[str]
        agent_name: Optional[str]
        agent_version: Optional[str]
        description: Optional[str]
        end_time: Optional[datetime]
        start_time: datetime
        trace_ids: Optional[list[str]]
        type: Literal[EvaluatorGenerationJobSourceType.TRACES]

        @overload
        def __init__(
                self, 
                *, 
                agent_id: Optional[str] = ..., 
                agent_name: Optional[str] = ..., 
                agent_version: Optional[str] = ..., 
                description: Optional[str] = ..., 
                end_time: Optional[datetime] = ..., 
                start_time: datetime, 
                trace_ids: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TracesPreviewEvalRunDataSource(TypedDict, total=False):
        key "agent_id": str
        key "agent_name": str
        key "end_time": datetime
        key "ingestion_delay_seconds": int
        key "lookback_hours": int
        key "max_traces": int
        key "trace_ids": List[str]
        type: Required[Literal["azure_ai_traces_preview"]]


    class azure.ai.projects.models.TrainingJob(_Model):
        id: Optional[str]
        name: str
        properties: TrainingJobProperties
        system_data: Optional[TrainingJobSystemData]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                properties: TrainingJobProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobAllNodes(TrainingJobNodeCollection, discriminator='All'):
        nodes_value_type: Literal["All"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobArtifact(_Model):
        content_length: Optional[int]
        path: str

        @overload
        def __init__(
                self, 
                *, 
                content_length: Optional[int] = ..., 
                path: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobArtifactContentInformation(_Model):
        content_length: Optional[int]
        content_uri: str
        path: str

        @overload
        def __init__(
                self, 
                *, 
                content_length: Optional[int] = ..., 
                content_uri: str, 
                path: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobInput(_Model):
        mode: Optional[Union[str, TrainingJobInputDeliveryMode]]
        path: Optional[str]
        type: Union[str, TrainingJobInputType]
        value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                mode: Optional[Union[str, TrainingJobInputDeliveryMode]] = ..., 
                path: Optional[str] = ..., 
                type: Union[str, TrainingJobInputType], 
                value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobInputDeliveryMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DIRECT = "Direct"
        DOWNLOAD = "Download"
        EVAL_DOWNLOAD = "EvalDownload"
        EVAL_MOUNT = "EvalMount"
        READ_ONLY_MOUNT = "ReadOnlyMount"
        READ_WRITE_MOUNT = "ReadWriteMount"


    class azure.ai.projects.models.TrainingJobInputType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_MODEL = "custom_model"
        LITERAL = "literal"
        ML_TABLE = "mltable"
        M_LFLOW_MODEL = "mlflow_model"
        TRITON_MODEL = "triton_model"
        URI_FILE = "uri_file"
        URI_FOLDER = "uri_folder"


    class azure.ai.projects.models.TrainingJobListViewType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE_ONLY = "ActiveOnly"
        ALL = "All"
        ARCHIVED_ONLY = "ArchivedOnly"


    class azure.ai.projects.models.TrainingJobNodeCollection(_Model):
        nodes_value_type: str

        @overload
        def __init__(
                self, 
                *, 
                nodes_value_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobOutput(_Model):
        asset_name: Optional[str]
        asset_version: Optional[str]
        base_model_id: Optional[str]
        description: Optional[str]
        mode: Optional[Union[str, TrainingJobOutputDeliveryMode]]
        type: Union[str, TrainingJobOutputType]
        uri: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                asset_name: Optional[str] = ..., 
                asset_version: Optional[str] = ..., 
                base_model_id: Optional[str] = ..., 
                description: Optional[str] = ..., 
                mode: Optional[Union[str, TrainingJobOutputDeliveryMode]] = ..., 
                type: Union[str, TrainingJobOutputType], 
                uri: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobOutputDeliveryMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DIRECT = "Direct"
        READ_WRITE_MOUNT = "ReadWriteMount"
        UPLOAD = "Upload"


    class azure.ai.projects.models.TrainingJobOutputType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_MODEL = "custom_model"
        ML_TABLE = "mltable"
        M_LFLOW_MODEL = "mlflow_model"
        SAFETENSORS_MODEL = "safetensors_model"
        TRITON_MODEL = "triton_model"
        URI_FILE = "uri_file"
        URI_FOLDER = "uri_folder"


    class azure.ai.projects.models.TrainingJobPriority(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "High"
        LOW = "Low"
        MID = "Mid"


    class azure.ai.projects.models.TrainingJobProperties(_Model):
        job_type: str

        @overload
        def __init__(
                self, 
                *, 
                job_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobQueueSettings(_Model):
        job_tier: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                job_tier: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobResourceConfiguration(_Model):
        docker_args: Optional[str]
        gpu_count: Optional[int]
        instance_count: Optional[int]
        instance_type: Optional[str]
        properties: Optional[dict[str, Any]]
        shm_size: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                docker_args: Optional[str] = ..., 
                gpu_count: Optional[int] = ..., 
                instance_count: Optional[int] = ..., 
                instance_type: Optional[str] = ..., 
                properties: Optional[dict[str, Any]] = ..., 
                shm_size: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobService(_Model):
        endpoint: Optional[str]
        error_message: Optional[str]
        job_service_type: Optional[str]
        nodes: Optional[TrainingJobAllNodes]
        port: Optional[int]
        properties: Optional[dict[str, str]]
        status: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                job_service_type: Optional[str] = ..., 
                nodes: Optional[TrainingJobAllNodes] = ..., 
                port: Optional[int] = ..., 
                properties: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobSystemData(_Model):
        created_at: Optional[datetime]
        created_by: Optional[str]
        created_by_type: Optional[str]
        last_modified_at: Optional[datetime]
        last_modified_by: Optional[str]
        last_modified_by_type: Optional[str]


    class azure.ai.projects.models.TrainingJobType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMMAND = "Command"


    class azure.ai.projects.models.TrainingJobsError(_Model):
        additional_info: Optional[list[TrainingJobsErrorAdditionalInfo]]
        code: str
        details: Optional[list[TrainingJobsError]]
        message: str
        target: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                additional_info: Optional[list[TrainingJobsErrorAdditionalInfo]] = ..., 
                code: str, 
                details: Optional[list[TrainingJobsError]] = ..., 
                message: str, 
                target: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobsErrorAdditionalInfo(_Model):
        info: dict[str, Any]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                info: dict[str, Any], 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TrainingJobsErrorResponse(_Model):
        error: TrainingJobsError

        @overload
        def __init__(
                self, 
                *, 
                error: TrainingJobsError
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TranscriptTextUsageDuration(CreateTranscriptionResponseJsonUsage, discriminator='duration'):
        seconds: timedelta
        type: Literal[CreateTranscriptionResponseJsonUsageType.DURATION]

        @overload
        def __init__(
                self, 
                *, 
                seconds: timedelta
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TranscriptTextUsageTokens(CreateTranscriptionResponseJsonUsage, discriminator='tokens'):
        input_token_details: Optional[TranscriptTextUsageTokensInputTokenDetails]
        input_tokens: int
        output_tokens: int
        total_tokens: int
        type: Literal[CreateTranscriptionResponseJsonUsageType.TOKENS]

        @overload
        def __init__(
                self, 
                *, 
                input_token_details: Optional[TranscriptTextUsageTokensInputTokenDetails] = ..., 
                input_tokens: int, 
                output_tokens: int, 
                total_tokens: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TranscriptTextUsageTokensInputTokenDetails(_Model):
        audio_tokens: Optional[int]
        text_tokens: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                audio_tokens: Optional[int] = ..., 
                text_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TranscriptionLanguage(_Model):
        code: str

        @overload
        def __init__(
                self, 
                *, 
                code: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TreatmentEffectType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHANGED = "Changed"
        DEGRADED = "Degraded"
        IMPROVED = "Improved"
        INCONCLUSIVE = "Inconclusive"
        TOO_FEW_SAMPLES = "TooFewSamples"


    class azure.ai.projects.models.Trigger(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TriggerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CRON = "Cron"
        ONE_TIME = "OneTime"
        RECURRENCE = "Recurrence"


    class azure.ai.projects.models.TwilioTelephonyBinding(TelephonyBinding, discriminator='twilio'):
        connection_name: str
        id: str
        incoming_call_url: str
        label: str
        phone_number: str
        provider: Literal[TelephonyProvider.TWILIO]

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                label: Optional[str] = ..., 
                phone_number: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.TwilioTelephonyBindingListItem(TelephonyBindingListItem, discriminator='twilio'):
        connection_name: str
        etag: str
        id: str
        incoming_call_url: str
        label: str
        phone_number: str
        provider: Literal[TelephonyProvider.TWILIO]

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str, 
                id: str, 
                incoming_call_url: str, 
                label: Optional[str] = ..., 
                phone_number: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UpdateMemoriesLROPoller(LROPoller[MemoryStoreUpdateCompletedResult]):
        property superseded_by: Optional[str]    # Read-only
        property update_id: str    # Read-only

        @classmethod
        def from_continuation_token(
                cls, 
                polling_method: PollingMethod[MemoryStoreUpdateCompletedResult], 
                continuation_token: str, 
                **kwargs: Any
            ) -> UpdateMemoriesLROPoller: ...


    class azure.ai.projects.models.UpdateModelVersionRequest(_Model):
        description: Optional[str]
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UpdateTelephonyBindingRequest(_Model):
        allowed_calling_numbers: Optional[list[str]]
        connection_name: Optional[str]
        label: Optional[str]
        phone_number: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                allowed_calling_numbers: Optional[list[str]] = ..., 
                connection_name: Optional[str] = ..., 
                label: Optional[str] = ..., 
                phone_number: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UpdateToolboxRequest(_Model):
        default_version: str

        @overload
        def __init__(
                self, 
                *, 
                default_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationAudioEffect(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BACKGROUND_TV = "background_tv"
        CROWD_CHATTER = "crowd_chatter"
        METRO_STATION = "metro_station"
        STREET_TRAFFIC = "street_traffic"
        TELEPHONIC_VOICE = "telephonic_voice"


    class azure.ai.projects.models.UserConversationSimulationAudioEffectsConfiguration(_Model):
        effects: Optional[list[Union[str, UserConversationSimulationAudioEffect]]]
        volume_percentage: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                effects: Optional[list[Union[str, UserConversationSimulationAudioEffect]]] = ..., 
                volume_percentage: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationConfiguration(_Model):
        audio_effects: Optional[UserConversationSimulationAudioEffectsConfiguration]
        conversation_repetitions: Optional[int]
        desired_num_turns: Optional[int]
        max_num_turns: Optional[int]
        simulator_type: Optional[Union[str, UserConversationSimulationSimulatorType]]
        user_behavior: Optional[UserConversationSimulationUserBehaviorConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                audio_effects: Optional[UserConversationSimulationAudioEffectsConfiguration] = ..., 
                conversation_repetitions: Optional[int] = ..., 
                desired_num_turns: Optional[int] = ..., 
                max_num_turns: Optional[int] = ..., 
                simulator_type: Optional[Union[str, UserConversationSimulationSimulatorType]] = ..., 
                user_behavior: Optional[UserConversationSimulationUserBehaviorConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationDefaultConfiguration(_Model):
        audio_effects: Optional[UserConversationSimulationAudioEffectsConfiguration]
        conversation_repetitions: Optional[int]
        desired_num_turns: Optional[int]
        enable_conversation_dataset_generation: Optional[bool]
        max_num_turns: Optional[int]
        output_conversation_dataset_name: Optional[str]
        simulator_type: Optional[Union[str, UserConversationSimulationSimulatorType]]
        user_behavior: Optional[UserConversationSimulationUserBehaviorConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                audio_effects: Optional[UserConversationSimulationAudioEffectsConfiguration] = ..., 
                conversation_repetitions: Optional[int] = ..., 
                desired_num_turns: Optional[int] = ..., 
                enable_conversation_dataset_generation: Optional[bool] = ..., 
                max_num_turns: Optional[int] = ..., 
                output_conversation_dataset_name: Optional[str] = ..., 
                simulator_type: Optional[Union[str, UserConversationSimulationSimulatorType]] = ..., 
                user_behavior: Optional[UserConversationSimulationUserBehaviorConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationDefaultInterruptionConfiguration(UserConversationSimulationInterruptionConfiguration, discriminator='default'):
        type: Literal["default"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationEvalRunDataSource(EvalRunDataSource, discriminator='azure_ai_user_conversation_simulation'):
        data_mapping: Optional[dict[str, str]]
        default_simulation_configuration: Optional[UserConversationSimulationDefaultConfiguration]
        model_configuration: EvaluationModelConfiguration
        source: UserConversationSimulationSource
        target: EvaluationTarget
        type: Literal["azure_ai_user_conversation_simulation"]

        @overload
        def __init__(
                self, 
                *, 
                data_mapping: Optional[dict[str, str]] = ..., 
                default_simulation_configuration: Optional[UserConversationSimulationDefaultConfiguration] = ..., 
                model_configuration: EvaluationModelConfiguration, 
                source: UserConversationSimulationSource, 
                target: EvaluationTarget
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationInlineTestCasesSource(_Model):
        test_cases: list[UserConversationSimulationTestCase]
        type: Literal["inline_user_conversation_simulation"]

        @overload
        def __init__(
                self, 
                *, 
                test_cases: list[UserConversationSimulationTestCase]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationInterruptionConfiguration(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationPreviewEvalRunDataSource(EvalRunDataSource, discriminator='azure_ai_user_conversation_simulation_preview'):
        data_mapping: Optional[dict[str, str]]
        default_simulation_configuration: Optional[UserConversationSimulationDefaultConfiguration]
        model_configuration: EvaluationModelConfiguration
        source: UserConversationSimulationSource
        target: EvaluationTarget
        type: Literal["azure_ai_user_conversation_simulation_preview"]

        @overload
        def __init__(
                self, 
                *, 
                data_mapping: Optional[dict[str, str]] = ..., 
                default_simulation_configuration: Optional[UserConversationSimulationDefaultConfiguration] = ..., 
                model_configuration: EvaluationModelConfiguration, 
                source: UserConversationSimulationSource, 
                target: EvaluationTarget
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationSimulatorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADVERSARIAL = "adversarial"
        DEFAULT = "default"


    class azure.ai.projects.models.UserConversationSimulationTestCase(_Model):
        simulation_configuration: Optional[UserConversationSimulationConfiguration]
        test_case_category: Optional[str]
        test_case_description: Optional[str]
        test_case_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                simulation_configuration: Optional[UserConversationSimulationConfiguration] = ..., 
                test_case_category: Optional[str] = ..., 
                test_case_description: Optional[str] = ..., 
                test_case_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserConversationSimulationUserBehaviorConfiguration(_Model):
        interruption: Optional[UserConversationSimulationInterruptionConfiguration]

        @overload
        def __init__(
                self, 
                *, 
                interruption: Optional[UserConversationSimulationInterruptionConfiguration] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserEvaluatorDiagnosticActor(EvaluatorDiagnosticActor, discriminator='user'):
        id: str
        type: Literal[EvaluatorDiagnosticActorType.USER]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.UserProfileMemoryItem(MemoryItem, discriminator='user_profile'):
        content: str
        kind: Literal[MemoryItemKind.USER_PROFILE]
        memory_id: str
        scope: str
        updated_at: datetime

        @overload
        def __init__(
                self, 
                *, 
                content: str, 
                memory_id: str, 
                scope: str, 
                updated_at: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VersionCreatedDiagnosticChange(EvaluatorDiagnostic, discriminator='version_created'):
        actor: EvaluatorDiagnosticActor
        change_type: Union[str, EvaluatorDiagnosticChangeType]
        evaluator_version: str
        explanation: str
        generation_job_id: Optional[str]
        id: str
        occurred_at: datetime
        prior_version: Optional[str]
        type: Literal[EvaluatorDiagnosticType.VERSION_CREATED]

        @overload
        def __init__(
                self, 
                *, 
                actor: EvaluatorDiagnosticActor, 
                change_type: Union[str, EvaluatorDiagnosticChangeType], 
                evaluator_version: str, 
                explanation: Optional[str] = ..., 
                generation_job_id: Optional[str] = ..., 
                id: str, 
                occurred_at: datetime, 
                prior_version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VersionIndicator(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VersionIndicatorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        VERSION_REF = "version_ref"


    class azure.ai.projects.models.VersionRefIndicator(VersionIndicator, discriminator='version_ref'):
        agent_version: str
        type: Literal[VersionIndicatorType.VERSION_REF]

        @overload
        def __init__(
                self, 
                *, 
                agent_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VersionSelectionRule(_Model):
        agent_version: str
        type: str

        @overload
        def __init__(
                self, 
                *, 
                agent_version: str, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VersionSelector(_Model):
        version_selection_rules: list[VersionSelectionRule]

        @overload
        def __init__(
                self, 
                *, 
                version_selection_rules: list[VersionSelectionRule]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VersionSelectorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FIXED_RATIO = "FixedRatio"


    class azure.ai.projects.models.VoiceAgentAnimationConfig(_Model):
        model_name: Optional[str]
        outputs: Optional[list[Union[str, VoiceAgentAnimationOutputType]]]

        @overload
        def __init__(
                self, 
                *, 
                model_name: Optional[str] = ..., 
                outputs: Optional[list[Union[str, VoiceAgentAnimationOutputType]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAnimationOutputType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BLENDSHAPES = "blendshapes"
        VISEME_ID = "viseme_id"


    class azure.ai.projects.models.VoiceAgentAudioConfig(_Model):
        input: Optional[VoiceAgentAudioInputConfig]
        output: Optional[VoiceAgentAudioOutputConfig]

        @overload
        def __init__(
                self, 
                *, 
                input: Optional[VoiceAgentAudioInputConfig] = ..., 
                output: Optional[VoiceAgentAudioOutputConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAudioInputConfig(_Model):
        echo_cancellation: Optional[VoiceAgentEchoCancellation]
        format: Optional[RealtimeAudioFormats]
        noise_reduction: Optional[VoiceAgentNoiseReduction]
        transcription: Optional[VoiceAgentInputTranscription]
        turn_detection: Optional[VoiceAgentTurnDetectionConfig]

        @overload
        def __init__(
                self, 
                *, 
                echo_cancellation: Optional[VoiceAgentEchoCancellation] = ..., 
                format: Optional[RealtimeAudioFormats] = ..., 
                noise_reduction: Optional[VoiceAgentNoiseReduction] = ..., 
                transcription: Optional[VoiceAgentInputTranscription] = ..., 
                turn_detection: Optional[VoiceAgentTurnDetectionConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAudioOutputConfig(VoiceAgentVoiceConfig):
        custom_lexicon_url: str
        custom_text_normalization_url: str
        custom_voice_endpoint_id: str
        format: Optional[RealtimeAudioFormats]
        output_audio_timestamp_types: Optional[list[Union[str, VoiceAgentAudioTimestampType]]]
        personal_voice_model: str
        pitch: str
        prefer_locales: list[str]
        speed: float
        style: str
        voice: str
        voice_locale: str
        voice_temperature: float
        voice_type: Union[str, VoiceType]
        volume: str

        @overload
        def __init__(
                self, 
                *, 
                custom_lexicon_url: Optional[str] = ..., 
                custom_text_normalization_url: Optional[str] = ..., 
                custom_voice_endpoint_id: Optional[str] = ..., 
                format: Optional[RealtimeAudioFormats] = ..., 
                output_audio_timestamp_types: Optional[list[Union[str, VoiceAgentAudioTimestampType]]] = ..., 
                personal_voice_model: Optional[str] = ..., 
                pitch: Optional[str] = ..., 
                prefer_locales: Optional[list[str]] = ..., 
                speed: Optional[float] = ..., 
                style: Optional[str] = ..., 
                voice: Optional[str] = ..., 
                voice_locale: Optional[str] = ..., 
                voice_temperature: Optional[float] = ..., 
                voice_type: Optional[Union[str, VoiceType]] = ..., 
                volume: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAudioTimestampType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        WORD = "word"


    class azure.ai.projects.models.VoiceAgentAvatarConfig(_Model):
        character: str
        customized: Optional[bool]
        model: Optional[str]
        output_audit_audio: Optional[bool]
        output_protocol: Optional[Union[str, VoiceAgentAvatarOutputProtocol]]
        scene: Optional[VoiceAgentAvatarScene]
        style: Optional[str]
        type: Union[str, VoiceAgentAvatarType]
        video: Optional[VoiceAgentAvatarVideoParams]

        @overload
        def __init__(
                self, 
                *, 
                character: str, 
                customized: Optional[bool] = ..., 
                model: Optional[str] = ..., 
                output_audit_audio: Optional[bool] = ..., 
                output_protocol: Optional[Union[str, VoiceAgentAvatarOutputProtocol]] = ..., 
                scene: Optional[VoiceAgentAvatarScene] = ..., 
                style: Optional[str] = ..., 
                type: Union[str, VoiceAgentAvatarType], 
                video: Optional[VoiceAgentAvatarVideoParams] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAvatarIceServer(_Model):
        credential: Optional[str]
        urls: list[str]
        username: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                credential: Optional[str] = ..., 
                urls: list[str], 
                username: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAvatarOutputProtocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        WEBRTC = "webrtc"
        WEBSOCKET = "websocket"


    class azure.ai.projects.models.VoiceAgentAvatarScene(_Model):
        amplitude: Optional[float]
        position_x: Optional[float]
        position_y: Optional[float]
        rotation_x: Optional[float]
        rotation_y: Optional[float]
        rotation_z: Optional[float]
        zoom: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                amplitude: Optional[float] = ..., 
                position_x: Optional[float] = ..., 
                position_y: Optional[float] = ..., 
                rotation_x: Optional[float] = ..., 
                rotation_y: Optional[float] = ..., 
                rotation_z: Optional[float] = ..., 
                zoom: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAvatarType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PHOTO_AVATAR = "photo_avatar"
        VIDEO_AVATAR = "video_avatar"


    class azure.ai.projects.models.VoiceAgentAvatarVideoBackground(_Model):
        color: Optional[str]
        image_url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                color: Optional[str] = ..., 
                image_url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAvatarVideoCrop(_Model):
        bottom_right: list[int]
        top_left: list[int]

        @overload
        def __init__(
                self, 
                *, 
                bottom_right: list[int], 
                top_left: list[int]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAvatarVideoParams(_Model):
        background: Optional[VoiceAgentAvatarVideoBackground]
        bitrate: Optional[int]
        crop: Optional[VoiceAgentAvatarVideoCrop]
        gop_size: Optional[int]
        resolution: Optional[VoiceAgentAvatarVideoResolution]

        @overload
        def __init__(
                self, 
                *, 
                background: Optional[VoiceAgentAvatarVideoBackground] = ..., 
                bitrate: Optional[int] = ..., 
                crop: Optional[VoiceAgentAvatarVideoCrop] = ..., 
                gop_size: Optional[int] = ..., 
                resolution: Optional[VoiceAgentAvatarVideoResolution] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAvatarVideoResolution(_Model):
        height: int
        width: int

        @overload
        def __init__(
                self, 
                *, 
                height: int, 
                width: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAzureSemanticVadEnTurnDetection(VoiceAgentTurnDetectionConfig, discriminator='azure_semantic_vad_en'):
        auto_truncate: bool
        create_response: Optional[bool]
        end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection]
        idle_timeout_ms: Optional[timedelta]
        interrupt_response: Optional[bool]
        prefix_padding_ms: Optional[timedelta]
        remove_filler_words: Optional[bool]
        silence_duration_ms: Optional[timedelta]
        speech_duration_ms: Optional[timedelta]
        threshold: Optional[float]
        type: Literal[VoiceAgentTurnDetectionType.AZURE_SEMANTIC_VAD_EN]

        @overload
        def __init__(
                self, 
                *, 
                auto_truncate: Optional[bool] = ..., 
                create_response: Optional[bool] = ..., 
                end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection] = ..., 
                idle_timeout_ms: Optional[timedelta] = ..., 
                interrupt_response: Optional[bool] = ..., 
                prefix_padding_ms: Optional[timedelta] = ..., 
                remove_filler_words: Optional[bool] = ..., 
                silence_duration_ms: Optional[timedelta] = ..., 
                speech_duration_ms: Optional[timedelta] = ..., 
                threshold: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAzureSemanticVadMultilingualTurnDetection(VoiceAgentTurnDetectionConfig, discriminator='azure_semantic_vad_multilingual'):
        auto_truncate: bool
        create_response: Optional[bool]
        end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection]
        idle_timeout_ms: Optional[timedelta]
        interrupt_response: Optional[bool]
        languages: Optional[list[str]]
        prefix_padding_ms: Optional[timedelta]
        remove_filler_words: Optional[bool]
        silence_duration_ms: Optional[timedelta]
        speech_duration_ms: Optional[timedelta]
        threshold: Optional[float]
        type: Literal[VoiceAgentTurnDetectionType.AZURE_SEMANTIC_VAD_MULTILINGUAL]

        @overload
        def __init__(
                self, 
                *, 
                auto_truncate: Optional[bool] = ..., 
                create_response: Optional[bool] = ..., 
                end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection] = ..., 
                idle_timeout_ms: Optional[timedelta] = ..., 
                interrupt_response: Optional[bool] = ..., 
                languages: Optional[list[str]] = ..., 
                prefix_padding_ms: Optional[timedelta] = ..., 
                remove_filler_words: Optional[bool] = ..., 
                silence_duration_ms: Optional[timedelta] = ..., 
                speech_duration_ms: Optional[timedelta] = ..., 
                threshold: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentAzureSemanticVadTurnDetection(VoiceAgentTurnDetectionConfig, discriminator='azure_semantic_vad'):
        auto_truncate: bool
        create_response: Optional[bool]
        end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection]
        idle_timeout_ms: Optional[timedelta]
        interrupt_response: Optional[bool]
        languages: Optional[list[str]]
        prefix_padding_ms: Optional[timedelta]
        remove_filler_words: Optional[bool]
        silence_duration_ms: Optional[timedelta]
        speech_duration_ms: Optional[timedelta]
        threshold: Optional[float]
        type: Literal[VoiceAgentTurnDetectionType.AZURE_SEMANTIC_VAD]

        @overload
        def __init__(
                self, 
                *, 
                auto_truncate: Optional[bool] = ..., 
                create_response: Optional[bool] = ..., 
                end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection] = ..., 
                idle_timeout_ms: Optional[timedelta] = ..., 
                interrupt_response: Optional[bool] = ..., 
                languages: Optional[list[str]] = ..., 
                prefix_padding_ms: Optional[timedelta] = ..., 
                remove_filler_words: Optional[bool] = ..., 
                silence_duration_ms: Optional[timedelta] = ..., 
                speech_duration_ms: Optional[timedelta] = ..., 
                threshold: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentBaseDefinition(AgentDefinition, discriminator='voice'):
        instructions: Optional[str]
        kind: Literal[AgentKind.VOICE]
        rai_config: RaiConfig
        store: Optional[bool]
        structured_inputs: Optional[dict[str, StructuredInputDefinition]]
        sub_protocol: str

        @overload
        def __init__(
                self, 
                *, 
                instructions: Optional[str] = ..., 
                rai_config: Optional[RaiConfig] = ..., 
                store: Optional[bool] = ..., 
                structured_inputs: Optional[dict[str, StructuredInputDefinition]] = ..., 
                sub_protocol: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentClientEventRtcCallSdpCreate(RealtimeClientEvent, discriminator='rtc.call.sdp.create'):
        event_id: Optional[str]
        sdp_offer: str
        session: Optional[VoiceAgentSessionUpdateConfig]
        type: Literal[VoiceAgentClientEventTypeExtension.RTC_CALL_SDP_CREATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                sdp_offer: str, 
                session: Optional[VoiceAgentSessionUpdateConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentClientEventSessionAvatarConnect(RealtimeClientEvent, discriminator='session.avatar.connect'):
        client_sdp: str
        event_id: Optional[str]
        type: Literal[VoiceAgentClientEventTypeExtension.SESSION_AVATAR_CONNECT]

        @overload
        def __init__(
                self, 
                *, 
                client_sdp: str, 
                event_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentClientEventSessionUpdate(_Model):
        event_id: Optional[str]
        session: VoiceAgentSessionUpdate
        type: Literal[RealtimeClientEventType.SESSION_UPDATE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: Optional[str] = ..., 
                session: VoiceAgentSessionUpdate, 
                type: Literal[RealtimeClientEventType.SESSION_UPDATE]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentClientEventTypeExtension(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RTC_CALL_SDP_CREATE = "rtc.call.sdp.create"
        SESSION_AVATAR_CONNECT = "session.avatar.connect"


    class azure.ai.projects.models.VoiceAgentCollectDtmfStartArguments(_Model):
        completion_mode: VoiceAgentDtmfCompletionMode
        first_digit_timeout: Optional[int]
        output_variable_name: Optional[str]
        secret: bool
        timeout: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                completion_mode: VoiceAgentDtmfCompletionMode, 
                first_digit_timeout: Optional[int] = ..., 
                output_variable_name: Optional[str] = ..., 
                secret: bool, 
                timeout: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentCollectDtmfSystemTool(VoiceAgentSystemTool, discriminator='collect_dtmf'):
        description: str
        name: Literal[VoiceAgentSystemToolName.COLLECT_DTMF]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentCollectSmsStartArguments(_Model):
        from_phone_number: str
        output_variable_name: Optional[str]
        secret: bool
        timeout: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                from_phone_number: str, 
                output_variable_name: Optional[str] = ..., 
                secret: bool, 
                timeout: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentCollectSmsSystemTool(VoiceAgentSystemTool, discriminator='collect_sms'):
        description: str
        name: Literal[VoiceAgentSystemToolName.COLLECT_SMS]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentCollectionStartArguments(_Model):
        output_variable_name: Optional[str]
        secret: bool
        timeout: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                output_variable_name: Optional[str] = ..., 
                secret: bool, 
                timeout: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentConversationItemTypeExtension(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SYSTEM_TOOL = "system_tool"


    class azure.ai.projects.models.VoiceAgentDefinition(VoiceAgentBaseDefinition, discriminator='realtime'):
        audio: Optional[VoiceAgentAudioConfig]
        avatar: Optional[VoiceAgentAvatarConfig]
        conversation_engine: Optional[VoiceConversationEngine]
        greeting: Optional[VoiceAgentGreetingConfig]
        include: Optional[list[Union[str, VoiceAgentSessionIncludeOption]]]
        instructions: str
        interim_response: Optional[VoiceAgentInterimResponseConfig]
        kind: Union[str, AgentKind]
        max_output_tokens: Optional[VoiceAgentMaxOutputTokens]
        model: Optional[str]
        model_type: Optional[Union[str, VoiceModelType]]
        output_modalities: Optional[list[Union[str, VoiceOutputModality]]]
        parallel_tool_calls: Optional[bool]
        post_call: Optional[VoiceAgentPostCallConfig]
        rai_config: RaiConfig
        soundscape: Optional[VoiceAgentSoundscapeConfig]
        store: bool
        structured_inputs: dict[str, StructuredInputDefinition]
        sub_protocol: Literal[VoiceAgentSubProtocol.REALTIME]
        subagent_config: Optional[VoiceAgentSubagentConfig]
        tool_choice: Optional[VoiceAgentToolChoice]
        tools: Optional[list[VoiceAgentTool]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[VoiceAgentAudioConfig] = ..., 
                avatar: Optional[VoiceAgentAvatarConfig] = ..., 
                conversation_engine: Optional[VoiceConversationEngine] = ..., 
                greeting: Optional[VoiceAgentGreetingConfig] = ..., 
                include: Optional[list[Union[str, VoiceAgentSessionIncludeOption]]] = ..., 
                instructions: Optional[str] = ..., 
                interim_response: Optional[VoiceAgentInterimResponseConfig] = ..., 
                max_output_tokens: Optional[VoiceAgentMaxOutputTokens] = ..., 
                model: Optional[str] = ..., 
                model_type: Optional[Union[str, VoiceModelType]] = ..., 
                output_modalities: Optional[list[Union[str, VoiceOutputModality]]] = ..., 
                parallel_tool_calls: Optional[bool] = ..., 
                post_call: Optional[VoiceAgentPostCallConfig] = ..., 
                rai_config: Optional[RaiConfig] = ..., 
                soundscape: Optional[VoiceAgentSoundscapeConfig] = ..., 
                store: Optional[bool] = ..., 
                structured_inputs: Optional[dict[str, StructuredInputDefinition]] = ..., 
                subagent_config: Optional[VoiceAgentSubagentConfig] = ..., 
                tool_choice: Optional[VoiceAgentToolChoice] = ..., 
                tools: Optional[list[VoiceAgentTool]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentDelegateSubagentConfig(VoiceAgentSubagentConfig, discriminator='delegate'):
        subagent_type: Literal[VoiceAgentSubagentType.DELEGATE]
        subagents: list[VoiceAgentSubagent]

        @overload
        def __init__(
                self, 
                *, 
                subagents: list[VoiceAgentSubagent]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentDigitRecognitionSystemTool(VoiceAgentSystemTool, discriminator='digit_recognition'):
        description: str
        name: Literal[VoiceAgentSystemToolName.DIGIT_RECOGNITION]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentDtmfFixedLengthCompletionMode(_Model):
        inter_digit_timeout: Optional[int]
        length: Optional[int]
        type: Literal["fixed_length"]

        @overload
        def __init__(
                self, 
                *, 
                inter_digit_timeout: Optional[int] = ..., 
                length: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentDtmfInterDigitSilenceCompletionMode(_Model):
        inter_digit_timeout: Optional[int]
        type: Literal["inter_digit_silence"]

        @overload
        def __init__(
                self, 
                *, 
                inter_digit_timeout: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentDtmfTerminator(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASTERISK = "*"
        NUMBER_SIGN = "#"


    class azure.ai.projects.models.VoiceAgentDtmfTerminatorCompletionMode(_Model):
        inter_digit_timeout: Optional[int]
        terminator: Union[str, VoiceAgentDtmfTerminator]
        type: Literal["terminator"]

        @overload
        def __init__(
                self, 
                *, 
                inter_digit_timeout: Optional[int] = ..., 
                terminator: Union[str, VoiceAgentDtmfTerminator]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentEchoCancellation(_Model):
        channels: Optional[int]
        reference_source: Optional[Union[str, VoiceAgentEchoCancellationReferenceSource]]
        type: Literal["server_echo_cancellation"]

        @overload
        def __init__(
                self, 
                *, 
                channels: Optional[int] = ..., 
                reference_source: Optional[Union[str, VoiceAgentEchoCancellationReferenceSource]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentEchoCancellationReferenceSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT = "client"
        SERVER = "server"


    class azure.ai.projects.models.VoiceAgentEndConversationSystemTool(VoiceAgentSystemTool, discriminator='end_conversation'):
        description: str
        name: Literal[VoiceAgentSystemToolName.END_CONVERSATION]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentEndOfUtteranceDetection(_Model):
        model: Union[str, VoiceAgentEndOfUtteranceDetectionModel]
        threshold_level: Optional[Union[str, VoiceAgentEndOfUtteranceThresholdLevel]]
        timeout_ms: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                model: Union[str, VoiceAgentEndOfUtteranceDetectionModel], 
                threshold_level: Optional[Union[str, VoiceAgentEndOfUtteranceThresholdLevel]] = ..., 
                timeout_ms: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentEndOfUtteranceDetectionModel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SEMANTIC_DETECTION_V1 = "semantic_detection_v1"
        SEMANTIC_DETECTION_V1_EN = "semantic_detection_v1_en"
        SEMANTIC_DETECTION_V1_MULTILINGUAL = "semantic_detection_v1_multilingual"
        SMART_END_OF_TURN_DETECTION = "smart_end_of_turn_detection"


    class azure.ai.projects.models.VoiceAgentEndOfUtteranceThresholdLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEFAULT = "default"
        HIGH = "high"
        LOW = "low"
        MEDIUM = "medium"


    class azure.ai.projects.models.VoiceAgentEventGridPostCallDestination(VoiceAgentPostCallDestination, discriminator='event_grid'):
        connection_name: str
        type: Literal[VoiceAgentPostCallDestinationType.EVENT_GRID]

        @overload
        def __init__(
                self, 
                *, 
                connection_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentFunctionTool(VoiceAgentTool, discriminator='function'):
        description: Optional[str]
        name: str
        parameters: Optional[RealtimeFunctionToolParameters]
        type: Literal[VoiceAgentToolType.FUNCTION]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                parameters: Optional[RealtimeFunctionToolParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentGreetingConfig(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentGreetingMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LLM_GENERATED = "llm_generated"
        TEMPLATE = "template"


    class azure.ai.projects.models.VoiceAgentHandoffAbortReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ERROR = "error"
        USER_INTERRUPTION = "user_interruption"


    class azure.ai.projects.models.VoiceAgentHandoffCondition(_Model):
        cancel_on_interruption: Optional[bool]
        condition: str
        delay_ms: Optional[timedelta]
        id: str
        target: str
        target_response: Optional[Union[str, VoiceAgentHandoffTargetResponse]]
        transfer_message: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                cancel_on_interruption: Optional[bool] = ..., 
                condition: str, 
                delay_ms: Optional[timedelta] = ..., 
                id: str, 
                target: str, 
                target_response: Optional[Union[str, VoiceAgentHandoffTargetResponse]] = ..., 
                transfer_message: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentHandoffEdgeState(_Model):
        cancel_on_interruption: Optional[bool]
        delay_ms: Optional[timedelta]
        id: str
        source: str
        target: str
        target_response: Optional[Union[str, VoiceAgentHandoffTargetResponse]]
        transfer_message: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                cancel_on_interruption: Optional[bool] = ..., 
                delay_ms: Optional[timedelta] = ..., 
                id: str, 
                source: str, 
                target: str, 
                target_response: Optional[Union[str, VoiceAgentHandoffTargetResponse]] = ..., 
                transfer_message: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentHandoffNodeState(_Model):
        display_description: str
        id: str
        implicit: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                display_description: str, 
                id: str, 
                implicit: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentHandoffPipelineFamily(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CASCADED = "cascaded"
        REALTIME = "realtime"


    class azure.ai.projects.models.VoiceAgentHandoffPolicy(_Model):
        max_attempts: Optional[int]
        max_transfers: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_attempts: Optional[int] = ..., 
                max_transfers: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentHandoffReasoningEffort(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "high"
        LOW = "low"
        MEDIUM = "medium"
        MINIMAL = "minimal"
        NONE = "none"
        XHIGH = "xhigh"


    class azure.ai.projects.models.VoiceAgentHandoffState(_Model):
        active_node_id: str
        attempt_count: int
        available_edge_ids: list[str]
        edges: list[VoiceAgentHandoffEdgeState]
        node_generation: int
        nodes: list[VoiceAgentHandoffNodeState]
        pipeline_family: Union[str, VoiceAgentHandoffPipelineFamily]
        transfer_count: int
        transfer_tool: VoiceAgentFunctionTool

        @overload
        def __init__(
                self, 
                *, 
                active_node_id: str, 
                attempt_count: int, 
                available_edge_ids: list[str], 
                edges: list[VoiceAgentHandoffEdgeState], 
                node_generation: int, 
                nodes: list[VoiceAgentHandoffNodeState], 
                pipeline_family: Union[str, VoiceAgentHandoffPipelineFamily], 
                transfer_count: int, 
                transfer_tool: VoiceAgentFunctionTool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentHandoffTargetResponse(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        NONE = "none"


    class azure.ai.projects.models.VoiceAgentHandoffVoiceAdaptation(_Model):
        type: Literal["auto"]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.models.VoiceAgentInlineSubagentConfig(VoiceAgentSubagentConfig, discriminator='inline'):
        handoff_policy: Optional[VoiceAgentHandoffPolicy]
        subagent_type: Literal[VoiceAgentSubagentType.INLINE]
        subagents: list[InlineVoiceSubagent]

        @overload
        def __init__(
                self, 
                *, 
                handoff_policy: Optional[VoiceAgentHandoffPolicy] = ..., 
                subagents: list[InlineVoiceSubagent]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentInputCollectionChannel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DTMF = "dtmf"
        SMS = "sms"


    class azure.ai.projects.models.VoiceAgentInputCollectionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "accepted"
        BUSY = "busy"
        CANCELLED = "cancelled"
        COMPLETED = "completed"
        DISPATCH_FAILED = "dispatch_failed"
        EXPIRED = "expired"
        FAILED = "failed"
        INVALID_ARGUMENTS = "invalid_arguments"
        INVALID_INPUT = "invalid_input"
        LISTENING = "listening"
        PROVIDER_ACCEPTED = "provider_accepted"
        PROVIDER_FAILED_OR_UNSUPPORTED = "provider_failed_or_unsupported"
        PROVIDER_NOT_EXECUTED = "provider_not_executed"
        PROVIDER_RESULT_UNCERTAIN = "provider_result_uncertain"
        STALE_COLLECTION = "stale_collection"
        TRANSFER_NOT_ANSWERED = "transfer_not_answered"
        UNSUPPORTED_CHANNEL = "unsupported_channel"


    class azure.ai.projects.models.VoiceAgentInputTranscription(_Model):
        custom_speech: Optional[dict[str, str]]
        delay: Optional[Literal["minimal", "low", "medium", "high", "xhigh"]]
        keywords: Optional[list[str]]
        language: Optional[str]
        languages: Optional[list[str]]
        model: Union[str, VoiceAgentInputTranscriptionModel]
        phrase_list: Optional[list[str]]
        profanity_filter: Optional[Union[str, VoiceAgentProfanityFilterMode]]
        prompt: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                custom_speech: Optional[dict[str, str]] = ..., 
                delay: Optional[Literal[minimal, low, medium, high, xhigh]] = ..., 
                keywords: Optional[list[str]] = ..., 
                language: Optional[str] = ..., 
                languages: Optional[list[str]] = ..., 
                model: Union[str, VoiceAgentInputTranscriptionModel], 
                phrase_list: Optional[list[str]] = ..., 
                profanity_filter: Optional[Union[str, VoiceAgentProfanityFilterMode]] = ..., 
                prompt: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentInputTranscriptionModel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_SPEECH = "azure-speech"
        AZURE_SPEECH_STREAMING = "azure-speech-streaming"
        GPT_4_O_MINI_TRANSCRIBE = "gpt-4o-mini-transcribe"
        GPT_4_O_TRANSCRIBE = "gpt-4o-transcribe"
        GPT_4_O_TRANSCRIBE_DIARIZE = "gpt-4o-transcribe-diarize"
        GPT_LIVE_TRANSCRIBE = "gpt-live-transcribe"
        GPT_REALTIME_WHISPER = "gpt-realtime-whisper"
        GPT_TRANSCRIBE = "gpt-transcribe"
        MAI_TRANSCRIBE = "mai-transcribe"
        WHISPER_1 = "whisper-1"


    class azure.ai.projects.models.VoiceAgentInterimResponseConfig(_Model):
        latency_threshold_ms: Optional[timedelta]
        triggers: Optional[list[Union[str, VoiceAgentInterimResponseTrigger]]]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                latency_threshold_ms: Optional[timedelta] = ..., 
                triggers: Optional[list[Union[str, VoiceAgentInterimResponseTrigger]]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentInterimResponseTrigger(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LATENCY = "latency"
        TOOL = "tool"


    class azure.ai.projects.models.VoiceAgentInterimResponseType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LLM_INTERIM_RESPONSE = "llm_interim_response"
        STATIC_INTERIM_RESPONSE = "static_interim_response"


    class azure.ai.projects.models.VoiceAgentLanguageDetectionArguments(_Model):
        language: str
        reason: str

        @overload
        def __init__(
                self, 
                *, 
                language: str, 
                reason: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLanguageDetectionSystemTool(VoiceAgentSystemTool, discriminator='language_detection'):
        description: str
        name: Literal[VoiceAgentSystemToolName.LANGUAGE_DETECTION]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveClientDelegation(VoiceAgentLiveDelegation, discriminator='client'):
        acknowledgement_delay_ms: Optional[int]
        type: Literal[VoiceAgentLiveDelegationType.CLIENT]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveClientDelegationConversationItem(VoiceAgentLiveDelegationConversationItem, discriminator='client'):
        commentary: Optional[str]
        created_at: datetime
        id: str
        response_id: str
        target: Literal[VoiceAgentLiveDelegationTarget.CLIENT]
        thinking: Optional[str]
        type: Union[str, VoiceAgentLiveConversationItemType]

        @overload
        def __init__(
                self, 
                *, 
                commentary: Optional[str] = ..., 
                created_at: datetime, 
                id: str, 
                response_id: Optional[str] = ..., 
                thinking: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveConversation(_Model):
        completed_at: Optional[datetime]
        created_at: datetime
        id: str
        last_error: Optional[ApiError]
        metadata: Optional[dict[str, str]]
        object: Literal["conversation"]
        status: Union[str, VoiceConversationStatus]
        usage: Optional[LiveSessionUsage]

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                created_at: datetime, 
                id: str, 
                last_error: Optional[ApiError] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                status: Union[str, VoiceConversationStatus], 
                usage: Optional[LiveSessionUsage] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveConversationItem(_Model):
        id: str
        type: str

        @overload
        def __init__(
                self, 
                *, 
                id: str, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveConversationItemType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DELEGATION = "delegation"
        INPUT = "input"
        OUTPUT = "output"


    class azure.ai.projects.models.VoiceAgentLiveDefinition(VoiceAgentBaseDefinition, discriminator='live'):
        audio: Optional[LiveInitialSessionAudioParam]
        delegation: Optional[VoiceAgentLiveDelegation]
        greeting: Optional[VoiceAgentTemplateGreetingConfig]
        instructions: str
        kind: Union[str, AgentKind]
        model: str
        model_type: Literal[VoiceModelType.SELF_DEPLOYED]
        rai_config: RaiConfig
        store: bool
        structured_inputs: dict[str, StructuredInputDefinition]
        sub_protocol: Literal[VoiceAgentSubProtocol.LIVE]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[LiveInitialSessionAudioParam] = ..., 
                delegation: Optional[VoiceAgentLiveDelegation] = ..., 
                greeting: Optional[VoiceAgentTemplateGreetingConfig] = ..., 
                instructions: Optional[str] = ..., 
                model: str, 
                model_type: Literal[VoiceModelType.SELF_DEPLOYED], 
                rai_config: Optional[RaiConfig] = ..., 
                store: Optional[bool] = ..., 
                structured_inputs: Optional[dict[str, StructuredInputDefinition]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveDelegation(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveDelegationConversationItem(VoiceAgentLiveConversationItem, discriminator='delegation'):
        created_at: datetime
        id: str
        response_id: Optional[str]
        target: str
        type: Literal[VoiceAgentLiveConversationItemType.DELEGATION]

        @overload
        def __init__(
                self, 
                *, 
                created_at: datetime, 
                id: str, 
                response_id: Optional[str] = ..., 
                target: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveDelegationItem(_Model):
        id: str
        response_id: Optional[str]
        target: Union[str, VoiceAgentLiveDelegationTarget]
        type: Literal["delegation"]

        @overload
        def __init__(
                self, 
                *, 
                id: str, 
                response_id: Optional[str] = ..., 
                target: Union[str, VoiceAgentLiveDelegationTarget]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveDelegationResultItem(_Model):
        commentary: Optional[str]
        thinking: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                commentary: Optional[str] = ..., 
                thinking: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveDelegationStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELLED = "cancelled"
        COMPLETED = "completed"
        FAILED = "failed"
        INCOMPLETE = "incomplete"
        IN_PROGRESS = "in_progress"


    class azure.ai.projects.models.VoiceAgentLiveDelegationTarget(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT = "client"
        FOUNDRY_MANAGED_AGENT = "foundry_managed_agent"
        RESPONSES = "responses"


    class azure.ai.projects.models.VoiceAgentLiveDelegationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT = "client"
        FOUNDRY_MANAGED_AGENT = "foundry_managed_agent"
        RESPONSES = "responses"


    class azure.ai.projects.models.VoiceAgentLiveFoundryManagedAgentDelegationItem(VoiceAgentLiveDelegationConversationItem, discriminator='foundry_managed_agent'):
        agent_name: str
        agent_version: str
        backend_conversation_id: Optional[str]
        created_at: datetime
        delegation_context: Optional[str]
        id: str
        offset_ms: timedelta
        output: list[VoiceAgentLiveDelegationResultItem]
        response_id: str
        status: Union[str, VoiceAgentLiveDelegationStatus]
        target: Literal[VoiceAgentLiveDelegationTarget.FOUNDRY_MANAGED_AGENT]
        type: Union[str, VoiceAgentLiveConversationItemType]

        @overload
        def __init__(
                self, 
                *, 
                agent_name: str, 
                agent_version: str, 
                backend_conversation_id: Optional[str] = ..., 
                created_at: datetime, 
                delegation_context: Optional[str] = ..., 
                id: str, 
                offset_ms: timedelta, 
                output: list[VoiceAgentLiveDelegationResultItem], 
                response_id: Optional[str] = ..., 
                status: Union[str, VoiceAgentLiveDelegationStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveInputConversationItem(VoiceAgentLiveConversationItem, discriminator='input'):
        audio: Optional[VoiceAudioItem]
        id: str
        transcription: Optional[str]
        type: Literal[VoiceAgentLiveConversationItemType.INPUT]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[VoiceAudioItem] = ..., 
                id: str, 
                transcription: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveManagedAgentDelegation(VoiceAgentLiveDelegation, discriminator='foundry_managed_agent'):
        agent_name: str
        agent_version: Optional[str]
        type: Literal[VoiceAgentLiveDelegationType.FOUNDRY_MANAGED_AGENT]

        @overload
        def __init__(
                self, 
                *, 
                agent_name: str, 
                agent_version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveOutputConversationItem(VoiceAgentLiveConversationItem, discriminator='output'):
        audio: Optional[VoiceAudioItem]
        id: str
        transcription: Optional[str]
        type: Literal[VoiceAgentLiveConversationItemType.OUTPUT]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[VoiceAudioItem] = ..., 
                id: str, 
                transcription: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveResponsesDelegation(VoiceAgentLiveDelegation, discriminator='responses'):
        acknowledgement_delay_ms: Optional[int]
        responses: LiveResponsesDelegationSettingsInputParam
        type: Literal[VoiceAgentLiveDelegationType.RESPONSES]

        @overload
        def __init__(
                self, 
                *, 
                acknowledgement_delay_ms: Optional[int] = ..., 
                responses: LiveResponsesDelegationSettingsInputParam
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveResponsesDelegationConversationItem(VoiceAgentLiveDelegationConversationItem, discriminator='responses'):
        created_at: datetime
        id: str
        output: Optional[str]
        response_id: str
        target: Literal[VoiceAgentLiveDelegationTarget.RESPONSES]
        type: Union[str, VoiceAgentLiveConversationItemType]

        @overload
        def __init__(
                self, 
                *, 
                created_at: datetime, 
                id: str, 
                output: Optional[str] = ..., 
                response_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLiveSessionResource(_Model):
        audio: Optional[LiveInitialSessionAudioParam]
        client: Optional[LiveClientConfigParam]
        delegation: Optional[VoiceAgentLiveDelegation]
        expires_at: int
        id: str
        input: Optional[list[LiveInitialItem]]
        instructions: Optional[str]
        model: Union[str, ModelIdsLive]
        safety_identifier: Optional[str]
        status: Literal["active"]
        store: Optional[bool]
        triggers: Optional[list[LiveDecisionTriggerInputParam]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[LiveInitialSessionAudioParam] = ..., 
                client: Optional[LiveClientConfigParam] = ..., 
                delegation: Optional[VoiceAgentLiveDelegation] = ..., 
                expires_at: int, 
                id: str, 
                input: Optional[list[LiveInitialItem]] = ..., 
                instructions: Optional[str] = ..., 
                model: Union[str, ModelIdsLive], 
                safety_identifier: Optional[str] = ..., 
                store: Optional[bool] = ..., 
                triggers: Optional[list[LiveDecisionTriggerInputParam]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLlmGeneratedGreetingConfig(VoiceAgentGreetingConfig, discriminator='llm_generated'):
        prompt: str
        tool_choice: Optional[VoiceAgentToolChoice]
        type: Literal[VoiceAgentGreetingMode.LLM_GENERATED]

        @overload
        def __init__(
                self, 
                *, 
                prompt: str, 
                tool_choice: Optional[VoiceAgentToolChoice] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentLlmInterimResponseConfig(VoiceAgentInterimResponseConfig, discriminator='llm_interim_response'):
        instructions: Optional[str]
        latency_threshold_ms: timedelta
        max_completion_tokens: Optional[int]
        model: Optional[str]
        triggers: Union[list[str, VoiceAgentInterimResponseTrigger]]
        type: Literal[VoiceAgentInterimResponseType.LLM_INTERIM_RESPONSE]

        @overload
        def __init__(
                self, 
                *, 
                instructions: Optional[str] = ..., 
                latency_threshold_ms: Optional[timedelta] = ..., 
                max_completion_tokens: Optional[int] = ..., 
                model: Optional[str] = ..., 
                triggers: Optional[list[Union[str, VoiceAgentInterimResponseTrigger]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentMcpTool(VoiceAgentTool, discriminator='mcp'):
        allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]]
        allowed_tools: Optional[Union[list[str], MCPToolFilter]]
        authorization: Optional[str]
        defer_loading: Optional[bool]
        headers: Optional[dict[str, str]]
        project_connection_id: Optional[str]
        require_approval: Optional[Union[MCPToolRequireApproval, Literal["always"], Literal["never"]]]
        response_scheduling: Optional[Union[str, VoiceAgentToolResponseScheduling]]
        server_description: Optional[str]
        server_label: str
        server_url: Optional[str]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[VoiceAgentToolType.MCP]

        @overload
        def __init__(
                self, 
                *, 
                allowed_callers: Optional[list[Union[str, CallableToolAllowedCaller]]] = ..., 
                allowed_tools: Optional[Union[list[str], MCPToolFilter]] = ..., 
                authorization: Optional[str] = ..., 
                defer_loading: Optional[bool] = ..., 
                headers: Optional[dict[str, str]] = ..., 
                project_connection_id: Optional[str] = ..., 
                require_approval: Optional[Union[MCPToolRequireApproval, Literal[always], Literal[never]]] = ..., 
                response_scheduling: Optional[Union[str, VoiceAgentToolResponseScheduling]] = ..., 
                server_description: Optional[str] = ..., 
                server_label: str, 
                server_url: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentNoiseReduction(_Model):
        type: Union[str, VoiceAgentNoiseReductionType]

        @overload
        def __init__(
                self, 
                *, 
                type: Union[str, VoiceAgentNoiseReductionType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentNoiseReductionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_DEEP_NOISE_SUPPRESSION = "azure_deep_noise_suppression"
        AZURE_DEEP_NOISE_SUPPRESSION_HEADSET = "azure_deep_noise_suppression_headset"
        AZURE_PERSONAL_NOISE_SUPPRESSION = "azure_personal_noise_suppression"
        FAR_FIELD = "far_field"
        NEAR_FIELD = "near_field"


    class azure.ai.projects.models.VoiceAgentPostCallConfig(_Model):
        destinations: list[VoiceAgentPostCallDestination]
        include: Optional[list[Union[str, VoiceAgentPostCallIncludeOption]]]

        @overload
        def __init__(
                self, 
                *, 
                destinations: list[VoiceAgentPostCallDestination], 
                include: Optional[list[Union[str, VoiceAgentPostCallIncludeOption]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentPostCallDestination(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentPostCallDestinationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EVENT_GRID = "event_grid"
        ROUTINE = "routine"


    class azure.ai.projects.models.VoiceAgentPostCallIncludeOption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUDIO = "audio"


    class azure.ai.projects.models.VoiceAgentProfanityFilterMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MASKED = "masked"
        REMOVED = "removed"
        UNFILTERED = "unfiltered"


    class azure.ai.projects.models.VoiceAgentRealtimeResponse(_Model):
        audio: Optional[VoiceResponseAudio]
        conversation_id: Optional[str]
        id: Optional[str]
        max_output_tokens: Optional[Union[int, Literal["inf"]]]
        metadata: Optional[Metadata]
        object: Optional[Literal["response"]]
        output: Optional[list[RealtimeConversationItem]]
        output_modalities: Optional[list[Literal["text", "audio"]]]
        status: Optional[Literal["completed", "cancelled", "failed", "incomplete", "in_progress"]]
        status_details: Optional[RealtimeResponseStatusDetails]
        usage: Optional[RealtimeResponseUsage]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[VoiceResponseAudio] = ..., 
                conversation_id: Optional[str] = ..., 
                id: Optional[str] = ..., 
                max_output_tokens: Optional[Union[int, Literal[inf]]] = ..., 
                metadata: Optional[Metadata] = ..., 
                object: Optional[Literal[response]] = ..., 
                output: Optional[list[RealtimeConversationItem]] = ..., 
                output_modalities: Optional[list[Literal[text, audio]]] = ..., 
                status: Optional[Literal[completed, cancelled, failed, incomplete, in_progress]] = ..., 
                status_details: Optional[RealtimeResponseStatusDetails] = ..., 
                usage: Optional[RealtimeResponseUsage] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentResponseCreateParams(_Model):
        audio: Optional[PickPropertiesVoiceAgentAudioConfig]
        conversation: Optional[Union[Literal["auto"], Literal["none"], str]]
        input: Optional[list[RealtimeResponseInputItem]]
        instructions: Optional[str]
        interim_response: Optional[VoiceAgentInterimResponseConfig]
        max_output_tokens: Optional[Union[int, Literal["inf"]]]
        metadata: Optional[Metadata]
        output_modalities: Optional[list[Union[str, VoiceOutputModality]]]
        parallel_tool_calls: Optional[bool]
        pre_generated_assistant_message: Optional[RealtimeConversationItem]
        reasoning: Optional[RealtimeReasoning]
        tool_choice: Optional[Union[str, ToolChoiceOptions, ToolChoiceFunction, ToolChoiceMCP]]
        tools: Optional[list[Union[RealtimeFunctionTool, MCPTool]]]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[PickPropertiesVoiceAgentAudioConfig] = ..., 
                conversation: Optional[Union[Literal[auto], Literal[none], str]] = ..., 
                input: Optional[list[RealtimeResponseInputItem]] = ..., 
                instructions: Optional[str] = ..., 
                interim_response: Optional[VoiceAgentInterimResponseConfig] = ..., 
                max_output_tokens: Optional[Union[int, Literal[inf]]] = ..., 
                metadata: Optional[Metadata] = ..., 
                output_modalities: Optional[list[Union[str, VoiceOutputModality]]] = ..., 
                parallel_tool_calls: Optional[bool] = ..., 
                pre_generated_assistant_message: Optional[RealtimeConversationItem] = ..., 
                reasoning: Optional[RealtimeReasoning] = ..., 
                tool_choice: Optional[Union[str, ToolChoiceOptions, ToolChoiceFunction, ToolChoiceMCP]] = ..., 
                tools: Optional[list[Union[RealtimeFunctionTool, MCPTool]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentRoutinePostCallDestination(VoiceAgentPostCallDestination, discriminator='routine'):
        name: str
        type: Literal[VoiceAgentPostCallDestinationType.ROUTINE]

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentRtcCallErrorDetails(_Model):
        code: Optional[str]
        message: str
        type: Union[str, VoiceAgentRtcCallErrorType]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                message: str, 
                type: Union[str, VoiceAgentRtcCallErrorType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentRtcCallErrorType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVALID_REQUEST_ERROR = "invalid_request_error"
        SERVER_ERROR = "server_error"


    class azure.ai.projects.models.VoiceAgentSemanticVadTurnDetection(VoiceAgentTurnDetectionConfig, discriminator='semantic_vad'):
        auto_truncate: bool
        create_response: Optional[bool]
        eagerness: Optional[Literal["low", "medium", "high", "auto"]]
        interrupt_response: Optional[bool]
        type: Literal[VoiceAgentTurnDetectionType.SEMANTIC_VAD]

        @overload
        def __init__(
                self, 
                *, 
                auto_truncate: Optional[bool] = ..., 
                create_response: Optional[bool] = ..., 
                eagerness: Optional[Literal[low, medium, high, auto]] = ..., 
                interrupt_response: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSendDtmfSystemTool(VoiceAgentSystemTool, discriminator='send_dtmf'):
        description: str
        name: Literal[VoiceAgentSystemToolName.SEND_DTMF]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSendSmsSystemTool(VoiceAgentSystemTool, discriminator='send_sms'):
        description: str
        name: Literal[VoiceAgentSystemToolName.SEND_SMS]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventInputCollectionStatus(RealtimeServerEvent, discriminator='input_collection.status'):
        call_id: str
        channel: Optional[Union[str, VoiceAgentInputCollectionChannel]]
        collection_id: Optional[str]
        event_id: Optional[str]
        output_ref: Optional[str]
        request_id: Optional[str]
        status: Union[str, VoiceAgentInputCollectionStatus]
        type: Literal[VoiceAgentServerEventTypeExtension.INPUT_COLLECTION_STATUS]
        value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                channel: Optional[Union[str, VoiceAgentInputCollectionChannel]] = ..., 
                collection_id: Optional[str] = ..., 
                event_id: Optional[str] = ..., 
                output_ref: Optional[str] = ..., 
                request_id: Optional[str] = ..., 
                status: Union[str, VoiceAgentInputCollectionStatus], 
                value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventResponseAnimationBlendshapesDelta(RealtimeServerEvent, discriminator='response.animation_blendshapes.delta'):
        content_index: int
        event_id: str
        frame_index: int
        frames: list[list[float]]
        item_id: str
        output_index: int
        response_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_ANIMATION_BLENDSHAPES_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                frame_index: int, 
                frames: list[list[float]], 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventResponseAnimationBlendshapesDone(RealtimeServerEvent, discriminator='response.animation_blendshapes.done'):
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_ANIMATION_BLENDSHAPES_DONE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventResponseAnimationVisemeDelta(RealtimeServerEvent, discriminator='response.animation_viseme.delta'):
        audio_offset_ms: timedelta
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_ANIMATION_VISEME_DELTA]
        viseme_id: int

        @overload
        def __init__(
                self, 
                *, 
                audio_offset_ms: timedelta, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str, 
                viseme_id: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventResponseAnimationVisemeDone(RealtimeServerEvent, discriminator='response.animation_viseme.done'):
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_ANIMATION_VISEME_DONE]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventResponseAudioTimestampDelta(RealtimeServerEvent, discriminator='response.audio_timestamp.delta'):
        audio_duration_ms: timedelta
        audio_offset_ms: timedelta
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        text: str
        timestamp_type: Literal[VoiceAgentAudioTimestampType.WORD]
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_AUDIO_TIMESTAMP_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                audio_duration_ms: timedelta, 
                audio_offset_ms: timedelta, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str, 
                text: str, 
                timestamp_type: Literal[VoiceAgentAudioTimestampType.WORD]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventResponseAudioTimestampDone(RealtimeServerEvent, discriminator='response.audio_timestamp.done'):
        content_index: int
        event_id: str
        item_id: str
        output_index: int
        response_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_AUDIO_TIMESTAMP_DONE]

        @overload
        def __init__(
                self, 
                *, 
                content_index: int, 
                event_id: str, 
                item_id: str, 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventResponseVideoDelta(RealtimeServerEvent, discriminator='response.video.delta'):
        codec: str
        delta: str
        event_id: str
        output_index: int
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_VIDEO_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                codec: str, 
                delta: str, 
                event_id: str, 
                output_index: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventRtcCallError(RealtimeServerEvent, discriminator='rtc.call.error'):
        error: VoiceAgentRtcCallErrorDetails
        event_id: Optional[str]
        operation: Optional[str]
        rtc_call_id: Optional[str]
        type: Literal[VoiceAgentServerEventTypeExtension.RTC_CALL_ERROR]

        @overload
        def __init__(
                self, 
                *, 
                error: VoiceAgentRtcCallErrorDetails, 
                event_id: Optional[str] = ..., 
                operation: Optional[str] = ..., 
                rtc_call_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventRtcCallSdpCreated(RealtimeServerEvent, discriminator='rtc.call.sdp.created'):
        event_id: str
        rtc_call_id: str
        sdp_answer: str
        type: Literal[VoiceAgentServerEventTypeExtension.RTC_CALL_SDP_CREATED]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                rtc_call_id: str, 
                sdp_answer: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionAvatarConnecting(RealtimeServerEvent, discriminator='session.avatar.connecting'):
        event_id: str
        server_sdp: str
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_AVATAR_CONNECTING]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                server_sdp: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionAvatarSwitchToIdle(RealtimeServerEvent, discriminator='session.avatar.switch_to_idle'):
        event_id: str
        turn_id: Optional[str]
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_AVATAR_SWITCH_TO_IDLE]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                turn_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionAvatarSwitchToSpeaking(RealtimeServerEvent, discriminator='session.avatar.switch_to_speaking'):
        event_id: str
        turn_id: Optional[str]
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_AVATAR_SWITCH_TO_SPEAKING]

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                turn_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionHandoffAborted(RealtimeServerEvent, discriminator='session.handoff.aborted'):
        edge_id: str
        error: Optional[RealtimeServerEventErrorError]
        event_id: str
        from_model: str
        from_node_id: str
        handoff_id: str
        node_generation: int
        reason: Union[str, VoiceAgentHandoffAbortReason]
        to_model: str
        to_node_id: str
        tool_call_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_HANDOFF_ABORTED]

        @overload
        def __init__(
                self, 
                *, 
                edge_id: str, 
                error: Optional[RealtimeServerEventErrorError] = ..., 
                event_id: str, 
                from_model: str, 
                from_node_id: str, 
                handoff_id: str, 
                node_generation: int, 
                reason: Union[str, VoiceAgentHandoffAbortReason], 
                to_model: str, 
                to_node_id: str, 
                tool_call_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionHandoffCompleted(RealtimeServerEvent, discriminator='session.handoff.completed'):
        duration_ms: timedelta
        edge_id: str
        event_id: str
        from_model: str
        from_node_id: str
        handoff_id: str
        node_generation: int
        prepare_duration_ms: timedelta
        to_model: str
        to_node_id: str
        tool_call_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_HANDOFF_COMPLETED]

        @overload
        def __init__(
                self, 
                *, 
                duration_ms: timedelta, 
                edge_id: str, 
                event_id: str, 
                from_model: str, 
                from_node_id: str, 
                handoff_id: str, 
                node_generation: int, 
                prepare_duration_ms: timedelta, 
                to_model: str, 
                to_node_id: str, 
                tool_call_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionHandoffStarted(RealtimeServerEvent, discriminator='session.handoff.started'):
        edge_id: str
        event_id: str
        from_model: str
        from_node_id: str
        handoff_id: str
        node_generation: int
        to_model: str
        to_node_id: str
        tool_call_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_HANDOFF_STARTED]

        @overload
        def __init__(
                self, 
                *, 
                edge_id: str, 
                event_id: str, 
                from_model: str, 
                from_node_id: str, 
                handoff_id: str, 
                node_generation: int, 
                to_model: str, 
                to_node_id: str, 
                tool_call_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionSubagentAborted(RealtimeServerEvent, discriminator='session.subagent.aborted'):
        call_id: str
        consultation_id: str
        event_id: str
        reason: Union[str, VoiceAgentSubagentAbortReason]
        subagent_name: str
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_SUBAGENT_ABORTED]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                consultation_id: str, 
                event_id: str, 
                reason: Union[str, VoiceAgentSubagentAbortReason], 
                subagent_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionSubagentCompleted(RealtimeServerEvent, discriminator='session.subagent.completed'):
        call_id: str
        consultation_id: str
        event_id: str
        subagent_name: str
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_SUBAGENT_COMPLETED]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                consultation_id: str, 
                event_id: str, 
                subagent_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSessionSubagentStarted(RealtimeServerEvent, discriminator='session.subagent.started'):
        call_id: str
        consultation_id: str
        event_id: str
        subagent_name: str
        type: Literal[VoiceAgentServerEventTypeExtension.SESSION_SUBAGENT_STARTED]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                consultation_id: str, 
                event_id: str, 
                subagent_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSystemToolArgumentsDelta(RealtimeServerEvent, discriminator='response.system_tool_arguments.delta'):
        call_id: str
        delta: str
        event_id: str
        item_id: str
        obfuscation: Optional[str]
        output_index: int
        response_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_SYSTEM_TOOL_ARGUMENTS_DELTA]

        @overload
        def __init__(
                self, 
                *, 
                call_id: str, 
                delta: str, 
                event_id: str, 
                item_id: str, 
                obfuscation: Optional[str] = ..., 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventSystemToolArgumentsDone(RealtimeServerEvent, discriminator='response.system_tool_arguments.done'):
        arguments: str
        call_id: str
        event_id: str
        item_id: str
        name: Union[str, VoiceAgentSystemToolName]
        output_index: int
        response_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.RESPONSE_SYSTEM_TOOL_ARGUMENTS_DONE]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                call_id: str, 
                event_id: str, 
                item_id: str, 
                name: Union[str, VoiceAgentSystemToolName], 
                output_index: int, 
                response_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventTypeExtension(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INPUT_COLLECTION_STATUS = "input_collection.status"
        RESPONSE_ANIMATION_BLENDSHAPES_DELTA = "response.animation_blendshapes.delta"
        RESPONSE_ANIMATION_BLENDSHAPES_DONE = "response.animation_blendshapes.done"
        RESPONSE_ANIMATION_VISEME_DELTA = "response.animation_viseme.delta"
        RESPONSE_ANIMATION_VISEME_DONE = "response.animation_viseme.done"
        RESPONSE_AUDIO_TIMESTAMP_DELTA = "response.audio_timestamp.delta"
        RESPONSE_AUDIO_TIMESTAMP_DONE = "response.audio_timestamp.done"
        RESPONSE_SYSTEM_TOOL_ARGUMENTS_DELTA = "response.system_tool_arguments.delta"
        RESPONSE_SYSTEM_TOOL_ARGUMENTS_DONE = "response.system_tool_arguments.done"
        RESPONSE_VIDEO_DELTA = "response.video.delta"
        RTC_CALL_ERROR = "rtc.call.error"
        RTC_CALL_SDP_CREATED = "rtc.call.sdp.created"
        SESSION_AVATAR_CONNECTING = "session.avatar.connecting"
        SESSION_AVATAR_SWITCH_TO_IDLE = "session.avatar.switch_to_idle"
        SESSION_AVATAR_SWITCH_TO_SPEAKING = "session.avatar.switch_to_speaking"
        SESSION_HANDOFF_ABORTED = "session.handoff.aborted"
        SESSION_HANDOFF_COMPLETED = "session.handoff.completed"
        SESSION_HANDOFF_STARTED = "session.handoff.started"
        SESSION_SUBAGENT_ABORTED = "session.subagent.aborted"
        SESSION_SUBAGENT_COMPLETED = "session.subagent.completed"
        SESSION_SUBAGENT_STARTED = "session.subagent.started"
        WARNING = "warning"


    class azure.ai.projects.models.VoiceAgentServerEventWarning(RealtimeServerEvent, discriminator='warning'):
        event_id: str
        type: Literal[VoiceAgentServerEventTypeExtension.WARNING]
        warning: VoiceAgentServerEventWarningDetails

        @overload
        def __init__(
                self, 
                *, 
                event_id: str, 
                warning: VoiceAgentServerEventWarningDetails
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerEventWarningDetails(_Model):
        code: Optional[str]
        message: str
        param: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                message: str, 
                param: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentServerVadTurnDetection(VoiceAgentTurnDetectionConfig, discriminator='server_vad'):
        auto_truncate: bool
        create_response: Optional[bool]
        end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection]
        idle_timeout_ms: Optional[int]
        interrupt_response: Optional[bool]
        prefix_padding_ms: Optional[int]
        silence_duration_ms: Optional[int]
        speech_duration_ms: Optional[timedelta]
        threshold: Optional[float]
        type: Literal[VoiceAgentTurnDetectionType.SERVER_VAD]

        @overload
        def __init__(
                self, 
                *, 
                auto_truncate: Optional[bool] = ..., 
                create_response: Optional[bool] = ..., 
                end_of_utterance_detection: Optional[VoiceAgentEndOfUtteranceDetection] = ..., 
                idle_timeout_ms: Optional[int] = ..., 
                interrupt_response: Optional[bool] = ..., 
                prefix_padding_ms: Optional[int] = ..., 
                silence_duration_ms: Optional[int] = ..., 
                speech_duration_ms: Optional[timedelta] = ..., 
                threshold: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSessionAvatarConfig(VoiceAgentAvatarConfig):
        character: str
        customized: bool
        ice_servers: Optional[list[VoiceAgentAvatarIceServer]]
        model: str
        output_audit_audio: bool
        output_protocol: Union[str, VoiceAgentAvatarOutputProtocol]
        scene: VoiceAgentAvatarScene
        style: str
        type: Union[str, VoiceAgentAvatarType]
        video: VoiceAgentAvatarVideoParams

        @overload
        def __init__(
                self, 
                *, 
                character: str, 
                customized: Optional[bool] = ..., 
                ice_servers: Optional[list[VoiceAgentAvatarIceServer]] = ..., 
                model: Optional[str] = ..., 
                output_audit_audio: Optional[bool] = ..., 
                output_protocol: Optional[Union[str, VoiceAgentAvatarOutputProtocol]] = ..., 
                scene: Optional[VoiceAgentAvatarScene] = ..., 
                style: Optional[str] = ..., 
                type: Union[str, VoiceAgentAvatarType], 
                video: Optional[VoiceAgentAvatarVideoParams] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSessionIncludeOption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FILE_SEARCH_CALL_RESULTS = "file_search_call.results"
        INPUT_AUDIO_TRANSCRIPTION_LOGPROBS = "item.input_audio_transcription.logprobs"
        INPUT_AUDIO_TRANSCRIPTION_PHRASES = "item.input_audio_transcription.phrases"


    class azure.ai.projects.models.VoiceAgentSessionResponseConfig(_Model):
        animation: Optional[VoiceAgentAnimationConfig]
        audio: Optional[VoiceAgentAudioConfig]
        avatar: Optional[VoiceAgentSessionAvatarConfig]
        expires_at: Optional[datetime]
        greeting: Optional[VoiceAgentGreetingConfig]
        handoff: Optional[VoiceAgentHandoffState]
        id: str
        include: Optional[list[Union[str, VoiceAgentSessionIncludeOption]]]
        instructions: Optional[str]
        interim_response: Optional[VoiceAgentInterimResponseConfig]
        max_output_tokens: Optional[VoiceAgentMaxOutputTokens]
        metadata: Optional[dict[str, str]]
        model: str
        object: Literal["session"]
        output_modalities: Optional[list[Union[str, VoiceOutputModality]]]
        parallel_tool_calls: Optional[bool]
        reasoning: Optional[RealtimeReasoning]
        temperature: Optional[float]
        tool_choice: Optional[VoiceAgentToolChoice]
        tools: Optional[list[VoiceAgentTool]]
        type: Literal["realtime"]

        @overload
        def __init__(
                self, 
                *, 
                animation: Optional[VoiceAgentAnimationConfig] = ..., 
                audio: Optional[VoiceAgentAudioConfig] = ..., 
                avatar: Optional[VoiceAgentSessionAvatarConfig] = ..., 
                expires_at: Optional[datetime] = ..., 
                greeting: Optional[VoiceAgentGreetingConfig] = ..., 
                handoff: Optional[VoiceAgentHandoffState] = ..., 
                id: str, 
                include: Optional[list[Union[str, VoiceAgentSessionIncludeOption]]] = ..., 
                instructions: Optional[str] = ..., 
                interim_response: Optional[VoiceAgentInterimResponseConfig] = ..., 
                max_output_tokens: Optional[VoiceAgentMaxOutputTokens] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                model: str, 
                output_modalities: Optional[list[Union[str, VoiceOutputModality]]] = ..., 
                parallel_tool_calls: Optional[bool] = ..., 
                reasoning: Optional[RealtimeReasoning] = ..., 
                temperature: Optional[float] = ..., 
                tool_choice: Optional[VoiceAgentToolChoice] = ..., 
                tools: Optional[list[VoiceAgentTool]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSessionUpdateConfig(_Model):
        animation: Optional[VoiceAgentAnimationConfig]
        audio: Optional[VoiceAgentAudioConfig]
        avatar: Optional[VoiceAgentSessionAvatarConfig]
        greeting: Optional[VoiceAgentGreetingConfig]
        include: Optional[list[Union[str, VoiceAgentSessionIncludeOption]]]
        instructions: Optional[str]
        interim_response: Optional[VoiceAgentInterimResponseConfig]
        max_output_tokens: Optional[VoiceAgentMaxOutputTokens]
        metadata: Optional[dict[str, str]]
        output_modalities: Optional[list[Union[str, VoiceOutputModality]]]
        parallel_tool_calls: Optional[bool]
        reasoning: Optional[RealtimeReasoning]
        temperature: Optional[float]
        tool_choice: Optional[VoiceAgentToolChoice]
        tools: Optional[list[VoiceAgentTool]]
        type: Literal["realtime"]

        @overload
        def __init__(
                self, 
                *, 
                animation: Optional[VoiceAgentAnimationConfig] = ..., 
                audio: Optional[VoiceAgentAudioConfig] = ..., 
                avatar: Optional[VoiceAgentSessionAvatarConfig] = ..., 
                greeting: Optional[VoiceAgentGreetingConfig] = ..., 
                include: Optional[list[Union[str, VoiceAgentSessionIncludeOption]]] = ..., 
                instructions: Optional[str] = ..., 
                interim_response: Optional[VoiceAgentInterimResponseConfig] = ..., 
                max_output_tokens: Optional[VoiceAgentMaxOutputTokens] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                output_modalities: Optional[list[Union[str, VoiceOutputModality]]] = ..., 
                parallel_tool_calls: Optional[bool] = ..., 
                reasoning: Optional[RealtimeReasoning] = ..., 
                temperature: Optional[float] = ..., 
                tool_choice: Optional[VoiceAgentToolChoice] = ..., 
                tools: Optional[list[VoiceAgentTool]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSoundscapeConfig(_Model):
        background: Optional[VoiceAgentSoundscapeTrackConfig]
        closing: Optional[VoiceAgentSoundscapeTrackConfig]
        opening: Optional[VoiceAgentSoundscapeTrackConfig]
        transfer: Optional[VoiceAgentSoundscapeTrackConfig]
        working: Optional[VoiceAgentSoundscapeWorkingTrackConfig]

        @overload
        def __init__(
                self, 
                *, 
                background: Optional[VoiceAgentSoundscapeTrackConfig] = ..., 
                closing: Optional[VoiceAgentSoundscapeTrackConfig] = ..., 
                opening: Optional[VoiceAgentSoundscapeTrackConfig] = ..., 
                transfer: Optional[VoiceAgentSoundscapeTrackConfig] = ..., 
                working: Optional[VoiceAgentSoundscapeWorkingTrackConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSoundscapeSound(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BUSY_STREET = "busy_street"
        CALL_CENTER = "call_center"
        DING1 = "ding1"
        DING2 = "ding2"
        OFFICE = "office"
        PEOPLE_TALKING = "people_talking"
        STREET_AND_METRO_STATION = "street_and_metro_station"


    class azure.ai.projects.models.VoiceAgentSoundscapeSourceConfig(_Model):
        name: Union[str, VoiceAgentSoundscapeSound]
        type: Literal["built_in"]

        @overload
        def __init__(
                self, 
                *, 
                name: Union[str, VoiceAgentSoundscapeSound]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSoundscapeTrackConfig(_Model):
        gain: Optional[float]
        source: VoiceAgentSoundscapeSourceConfig

        @overload
        def __init__(
                self, 
                *, 
                gain: Optional[float] = ..., 
                source: VoiceAgentSoundscapeSourceConfig
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSoundscapeWorkingTrackConfig(_Model):
        delay_ms: Optional[timedelta]
        gain: Optional[float]
        source: VoiceAgentSoundscapeSourceConfig

        @overload
        def __init__(
                self, 
                *, 
                delay_ms: Optional[timedelta] = ..., 
                gain: Optional[float] = ..., 
                source: VoiceAgentSoundscapeSourceConfig
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentStaticInterimResponseConfig(VoiceAgentInterimResponseConfig, discriminator='static_interim_response'):
        latency_threshold_ms: timedelta
        texts: Optional[list[str]]
        triggers: Union[list[str, VoiceAgentInterimResponseTrigger]]
        type: Literal[VoiceAgentInterimResponseType.STATIC_INTERIM_RESPONSE]

        @overload
        def __init__(
                self, 
                *, 
                latency_threshold_ms: Optional[timedelta] = ..., 
                texts: Optional[list[str]] = ..., 
                triggers: Optional[list[Union[str, VoiceAgentInterimResponseTrigger]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSubProtocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LIVE = "live"
        REALTIME = "realtime"


    class azure.ai.projects.models.VoiceAgentSubagent(_Model):
        agent_capabilities: str
        agent_name: str
        agent_version: Optional[str]
        invoke_timeout: Optional[timedelta]
        response_policy: Optional[VoiceAgentSubagentResponsePolicy]

        @overload
        def __init__(
                self, 
                *, 
                agent_capabilities: str, 
                agent_name: str, 
                agent_version: Optional[str] = ..., 
                invoke_timeout: Optional[timedelta] = ..., 
                response_policy: Optional[VoiceAgentSubagentResponsePolicy] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSubagentAbortReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELLED = "cancelled"
        FAILED = "failed"
        STOPPED_BY_USER = "stopped_by_user"
        SUPERSEDED = "superseded"
        TIMEOUT = "timeout"
        UNKNOWN_TARGET = "unknown_target"


    class azure.ai.projects.models.VoiceAgentSubagentConfig(_Model):
        subagent_type: str

        @overload
        def __init__(
                self, 
                *, 
                subagent_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSubagentResponsePolicy(_Model):
        ack_instructions: Optional[str]
        enable_delta_progress: Optional[bool]
        gap_filling_instructions: Optional[str]
        gap_filling_interval: Optional[timedelta]
        immediate_ack: Optional[bool]
        progress_instructions: Optional[str]
        progress_update_interval: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                ack_instructions: Optional[str] = ..., 
                enable_delta_progress: Optional[bool] = ..., 
                gap_filling_instructions: Optional[str] = ..., 
                gap_filling_interval: Optional[timedelta] = ..., 
                immediate_ack: Optional[bool] = ..., 
                progress_instructions: Optional[str] = ..., 
                progress_update_interval: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSubagentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DELEGATE = "delegate"
        INLINE = "inline"


    class azure.ai.projects.models.VoiceAgentSystemTool(VoiceAgentTool, discriminator='system'):
        description: Optional[str]
        name: str
        timeout: Optional[timedelta]
        type: Literal[VoiceAgentToolType.SYSTEM]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: str, 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSystemToolItem(RealtimeConversationItem, discriminator='system_tool'):
        arguments: str
        call_id: str
        created_at: Optional[datetime]
        id: Optional[str]
        name: Union[str, VoiceAgentSystemToolName]
        object: Optional[Literal["item"]]
        response_id: Optional[str]
        status: Union[str, VoiceAgentSystemToolItemStatus]
        type: Literal[VoiceAgentConversationItemTypeExtension.SYSTEM_TOOL]

        @overload
        def __init__(
                self, 
                *, 
                arguments: str, 
                call_id: str, 
                id: Optional[str] = ..., 
                name: Union[str, VoiceAgentSystemToolName], 
                object: Optional[Literal[item]] = ..., 
                status: Union[str, VoiceAgentSystemToolItemStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentSystemToolItemStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "completed"
        INCOMPLETE = "incomplete"
        IN_PROGRESS = "in_progress"


    class azure.ai.projects.models.VoiceAgentSystemToolName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COLLECT_DTMF = "collect_dtmf"
        COLLECT_SMS = "collect_sms"
        DIGIT_RECOGNITION = "digit_recognition"
        END_CONVERSATION = "end_conversation"
        LANGUAGE_DETECTION = "language_detection"
        SEND_DTMF = "send_dtmf"
        SEND_SMS = "send_sms"
        TRANSFER = "transfer"


    class azure.ai.projects.models.VoiceAgentTemplateGreetingConfig(VoiceAgentGreetingConfig, discriminator='template'):
        text: str
        type: Literal[VoiceAgentGreetingMode.TEMPLATE]

        @overload
        def __init__(
                self, 
                *, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTool(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentToolResponseScheduling(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERRUPT = "interrupt"
        SILENT = "silent"
        SKIP_IF_BUSY = "skip_if_busy"
        WHEN_IDLE = "when_idle"


    class azure.ai.projects.models.VoiceAgentToolType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FUNCTION = "function"
        MCP = "mcp"
        SYSTEM = "system"
        TOOLBOX = "toolbox"


    class azure.ai.projects.models.VoiceAgentToolboxTool(VoiceAgentTool, discriminator='toolbox'):
        response_scheduling: Optional[Union[str, VoiceAgentToolResponseScheduling]]
        toolbox_name: str
        toolbox_version: str
        type: Literal[VoiceAgentToolType.TOOLBOX]

        @overload
        def __init__(
                self, 
                *, 
                response_scheduling: Optional[Union[str, VoiceAgentToolResponseScheduling]] = ..., 
                toolbox_name: str, 
                toolbox_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTranscriptionPhrase(_Model):
        confidence: Optional[float]
        duration_milliseconds: timedelta
        locale: Optional[str]
        offset_milliseconds: timedelta
        text: str
        words: Optional[list[VoiceAgentTranscriptionWord]]

        @overload
        def __init__(
                self, 
                *, 
                confidence: Optional[float] = ..., 
                duration_milliseconds: timedelta, 
                locale: Optional[str] = ..., 
                offset_milliseconds: timedelta, 
                text: str, 
                words: Optional[list[VoiceAgentTranscriptionWord]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTranscriptionWord(_Model):
        duration_milliseconds: timedelta
        offset_milliseconds: timedelta
        text: str

        @overload
        def __init__(
                self, 
                *, 
                duration_milliseconds: timedelta, 
                offset_milliseconds: timedelta, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTransferDestination(_Model):
        type: Union[str, VoiceAgentTransferDestinationType]
        value: str

        @overload
        def __init__(
                self, 
                *, 
                type: Union[str, VoiceAgentTransferDestinationType], 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTransferDestinationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PHONE_NUMBER = "phone_number"
        SIP = "sip"
        TEAMS = "teams"


    class azure.ai.projects.models.VoiceAgentTransferRouting(_Model):
        ring_timeout: Optional[timedelta]
        strategy: Union[str, VoiceAgentTransferStrategy]

        @overload
        def __init__(
                self, 
                *, 
                ring_timeout: Optional[timedelta] = ..., 
                strategy: Union[str, VoiceAgentTransferStrategy]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTransferStrategy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PARALLEL = "parallel"
        RANDOM = "random"
        SEQUENTIAL = "sequential"


    class azure.ai.projects.models.VoiceAgentTransferSystemTool(VoiceAgentSystemTool, discriminator='transfer'):
        description: str
        name: Literal[VoiceAgentSystemToolName.TRANSFER]
        require_handoff: Optional[bool]
        targets: list[VoiceAgentTransferTarget]
        timeout: timedelta
        type: Union[str, VoiceAgentToolType]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                require_handoff: Optional[bool] = ..., 
                targets: list[VoiceAgentTransferTarget], 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTransferTarget(_Model):
        description: Optional[str]
        destinations: list[VoiceAgentTransferDestination]
        name: str
        routing: VoiceAgentTransferRouting

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                destinations: list[VoiceAgentTransferDestination], 
                name: str, 
                routing: VoiceAgentTransferRouting
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTransport(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        WEBRTC = "webrtc"
        WEBSOCKET = "websocket"


    class azure.ai.projects.models.VoiceAgentTurnDetectionConfig(_Model):
        auto_truncate: Optional[bool]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                auto_truncate: Optional[bool] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAgentTurnDetectionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_SEMANTIC_VAD = "azure_semantic_vad"
        AZURE_SEMANTIC_VAD_EN = "azure_semantic_vad_en"
        AZURE_SEMANTIC_VAD_MULTILINGUAL = "azure_semantic_vad_multilingual"
        SEMANTIC_VAD = "semantic_vad"
        SERVER_VAD = "server_vad"


    class azure.ai.projects.models.VoiceAgentVoiceConfig(_Model):
        custom_lexicon_url: Optional[str]
        custom_text_normalization_url: Optional[str]
        custom_voice_endpoint_id: Optional[str]
        personal_voice_model: Optional[str]
        pitch: Optional[str]
        prefer_locales: Optional[list[str]]
        speed: Optional[float]
        style: Optional[str]
        voice: Optional[str]
        voice_locale: Optional[str]
        voice_temperature: Optional[float]
        voice_type: Optional[Union[str, VoiceType]]
        volume: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                custom_lexicon_url: Optional[str] = ..., 
                custom_text_normalization_url: Optional[str] = ..., 
                custom_voice_endpoint_id: Optional[str] = ..., 
                personal_voice_model: Optional[str] = ..., 
                pitch: Optional[str] = ..., 
                prefer_locales: Optional[list[str]] = ..., 
                speed: Optional[float] = ..., 
                style: Optional[str] = ..., 
                voice: Optional[str] = ..., 
                voice_locale: Optional[str] = ..., 
                voice_temperature: Optional[float] = ..., 
                voice_type: Optional[Union[str, VoiceType]] = ..., 
                volume: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAudioCodec(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PCM16 = "pcm16"
        PCMA = "pcma"
        PCMU = "pcmu"


    class azure.ai.projects.models.VoiceAudioContainerFormat(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        WAV = "wav"


    class azure.ai.projects.models.VoiceAudioItem(_Model):
        blob_uri: Optional[str]
        channels: Optional[int]
        codec: Optional[Union[str, VoiceAudioCodec]]
        conversation_id: str
        duration_ms: Optional[timedelta]
        format: Optional[Union[str, VoiceAudioContainerFormat]]
        item_id: str
        role: Optional[Union[str, VoiceAudioRole]]
        sample_rate: Optional[int]
        start_offset_ms: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                blob_uri: Optional[str] = ..., 
                channels: Optional[int] = ..., 
                codec: Optional[Union[str, VoiceAudioCodec]] = ..., 
                conversation_id: str, 
                duration_ms: Optional[timedelta] = ..., 
                format: Optional[Union[str, VoiceAudioContainerFormat]] = ..., 
                item_id: str, 
                role: Optional[Union[str, VoiceAudioRole]] = ..., 
                sample_rate: Optional[int] = ..., 
                start_offset_ms: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceAudioRole(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT = "agent"
        USER = "user"


    class azure.ai.projects.models.VoiceConversation(_Model):
        completed_at: Optional[datetime]
        created_at: datetime
        id: str
        last_error: Optional[ApiError]
        metadata: Optional[dict[str, str]]
        object: Literal["conversation"]
        status: Union[str, VoiceConversationStatus]
        usage: Optional[RealtimeResponseUsage]

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                created_at: datetime, 
                id: str, 
                last_error: Optional[ApiError] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                status: Union[str, VoiceConversationStatus], 
                usage: Optional[RealtimeResponseUsage] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceConversationEngine(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceConversationEngineType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HOSTED_AGENT = "hosted_agent"


    class azure.ai.projects.models.VoiceConversationStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "completed"
        FAILED = "failed"
        IN_PROGRESS = "in_progress"


    class azure.ai.projects.models.VoiceGeneratedAudioItem(_Model):
        blob_uri: Optional[str]
        channels: Optional[int]
        codec: Optional[Union[str, VoiceAudioCodec]]
        conversation_id: str
        duration_ms: Optional[timedelta]
        format: Optional[Union[str, VoiceAudioContainerFormat]]
        item_id: str
        role: Optional[Union[str, VoiceAudioRole]]
        sample_rate: Optional[int]
        start_offset_ms: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                blob_uri: Optional[str] = ..., 
                channels: Optional[int] = ..., 
                codec: Optional[Union[str, VoiceAudioCodec]] = ..., 
                conversation_id: str, 
                duration_ms: Optional[timedelta] = ..., 
                format: Optional[Union[str, VoiceAudioContainerFormat]] = ..., 
                item_id: str, 
                role: Optional[Union[str, VoiceAudioRole]] = ..., 
                sample_rate: Optional[int] = ..., 
                start_offset_ms: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceHostedAgentConversationEngine(VoiceConversationEngine, discriminator='hosted_agent'):
        name: str
        type: Literal[VoiceConversationEngineType.HOSTED_AGENT]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceModelType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MANAGED = "managed"
        SELF_DEPLOYED = "self_deployed"


    class azure.ai.projects.models.VoiceOutputModality(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANIMATION = "animation"
        AUDIO = "audio"
        AVATAR = "avatar"
        TEXT = "text"


    class azure.ai.projects.models.VoiceRecording(_Model):
        blob_uri: Optional[str]
        channel_layout: VoiceRecordingChannelLayout
        channels: int
        conversation_id: str
        duration_ms: timedelta
        format: Union[str, VoiceAudioContainerFormat]
        sample_rate: int

        @overload
        def __init__(
                self, 
                *, 
                blob_uri: Optional[str] = ..., 
                channel_layout: VoiceRecordingChannelLayout, 
                channels: int, 
                conversation_id: str, 
                duration_ms: timedelta, 
                format: Union[str, VoiceAudioContainerFormat], 
                sample_rate: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceRecordingChannelLayout(_Model):
        left: Literal[VoiceAudioRole.USER]
        right: Literal[VoiceAudioRole.AGENT]

        @overload
        def __init__(
                self, 
                *, 
                left: Literal[VoiceAudioRole.USER], 
                right: Literal[VoiceAudioRole.AGENT]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceResponse(_Model):
        audio: Optional[VoiceResponseAudio]
        completed_at: Optional[datetime]
        conversation_id: Optional[str]
        created_at: Optional[datetime]
        id: Optional[str]
        max_output_tokens: Optional[Union[int, Literal["inf"]]]
        metadata: Optional[Metadata]
        object: Optional[Literal["response"]]
        output: Optional[list[RealtimeConversationItem]]
        output_modalities: Optional[list[Literal["text", "audio"]]]
        status: Optional[Literal["completed", "cancelled", "failed", "incomplete", "in_progress"]]
        status_details: Optional[RealtimeResponseStatusDetails]
        temperature: Optional[float]
        usage: Optional[RealtimeResponseUsage]

        @overload
        def __init__(
                self, 
                *, 
                audio: Optional[VoiceResponseAudio] = ..., 
                completed_at: Optional[datetime] = ..., 
                conversation_id: Optional[str] = ..., 
                created_at: Optional[datetime] = ..., 
                id: Optional[str] = ..., 
                max_output_tokens: Optional[Union[int, Literal[inf]]] = ..., 
                metadata: Optional[Metadata] = ..., 
                object: Optional[Literal[response]] = ..., 
                output: Optional[list[RealtimeConversationItem]] = ..., 
                output_modalities: Optional[list[Literal[text, audio]]] = ..., 
                status: Optional[Literal[completed, cancelled, failed, incomplete, in_progress]] = ..., 
                status_details: Optional[RealtimeResponseStatusDetails] = ..., 
                temperature: Optional[float] = ..., 
                usage: Optional[RealtimeResponseUsage] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceResponseAudio(_Model):
        output: Optional[VoiceResponseAudioOutput]

        @overload
        def __init__(
                self, 
                *, 
                output: Optional[VoiceResponseAudioOutput] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceResponseAudioOutput(_Model):
        format: Optional[RealtimeAudioFormats]
        voice: Optional[str]
        voice_locale: Optional[str]
        voice_type: Optional[Union[str, VoiceType]]

        @overload
        def __init__(
                self, 
                *, 
                format: Optional[RealtimeAudioFormats] = ..., 
                voice: Optional[str] = ..., 
                voice_locale: Optional[str] = ..., 
                voice_type: Optional[Union[str, VoiceType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.VoiceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVATAR_VOICE_SYNC = "avatar-voice-sync"
        AZURE_CUSTOM = "azure-custom"
        AZURE_PERSONAL = "azure-personal"
        AZURE_REALTIME_NATIVE = "azure-realtime-native"
        AZURE_STANDARD = "azure-standard"
        OPENAI = "openai"


    class azure.ai.projects.models.WebIQPreviewTool(Tool, discriminator='web_iq_preview'):
        project_connection_id: str
        require_approval: Optional[Union[MCPToolRequireApproval, str]]
        server_label: Optional[str]
        type: Literal[ToolType.WEB_IQ_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                project_connection_id: str, 
                require_approval: Optional[Union[MCPToolRequireApproval, str]] = ..., 
                server_label: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WebIQPreviewToolboxTool(ToolboxTool, discriminator='web_iq_preview'):
        description: str
        name: str
        project_connection_id: str
        require_approval: Optional[Union[MCPToolRequireApproval, str]]
        server_label: Optional[str]
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.WEB_IQ_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                project_connection_id: str, 
                require_approval: Optional[Union[MCPToolRequireApproval, str]] = ..., 
                server_label: Optional[str] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WebSearchApproximateLocation(_Model):
        city: Optional[str]
        country: Optional[str]
        region: Optional[str]
        timezone: Optional[str]
        type: Literal["approximate"]

        @overload
        def __init__(
                self, 
                *, 
                city: Optional[str] = ..., 
                country: Optional[str] = ..., 
                region: Optional[str] = ..., 
                timezone: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WebSearchConfiguration(_Model):
        instance_name: str
        project_connection_id: str

        @overload
        def __init__(
                self, 
                *, 
                instance_name: str, 
                project_connection_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WebSearchPreviewTool(Tool, discriminator='web_search_preview'):
        search_content_types: Optional[list[Union[str, SearchContentType]]]
        search_context_size: Optional[Union[str, SearchContextSize]]
        type: Literal[ToolType.WEB_SEARCH_PREVIEW]
        user_location: Optional[ApproximateLocation]

        @overload
        def __init__(
                self, 
                *, 
                search_content_types: Optional[list[Union[str, SearchContentType]]] = ..., 
                search_context_size: Optional[Union[str, SearchContextSize]] = ..., 
                user_location: Optional[ApproximateLocation] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WebSearchTool(Tool, discriminator='web_search'):
        custom_search_configuration: Optional[WebSearchConfiguration]
        description: Optional[str]
        external_web_access: Optional[bool]
        filters: Optional[WebSearchToolFilters]
        name: Optional[str]
        search_context_size: Optional[Literal["low", "medium", "high"]]
        tool_configs: Optional[dict[str, ToolConfig]]
        type: Literal[ToolType.WEB_SEARCH]
        user_location: Optional[WebSearchApproximateLocation]

        @overload
        def __init__(
                self, 
                *, 
                custom_search_configuration: Optional[WebSearchConfiguration] = ..., 
                description: Optional[str] = ..., 
                external_web_access: Optional[bool] = ..., 
                filters: Optional[WebSearchToolFilters] = ..., 
                name: Optional[str] = ..., 
                search_context_size: Optional[Literal[low, medium, high]] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ..., 
                user_location: Optional[WebSearchApproximateLocation] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WebSearchToolFilters(_Model):
        allowed_domains: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                allowed_domains: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WebSearchToolboxTool(ToolboxTool, discriminator='web_search'):
        custom_search_configuration: Optional[WebSearchConfiguration]
        description: str
        external_web_access: Optional[bool]
        filters: Optional[WebSearchToolFilters]
        name: str
        search_context_size: Optional[Literal["low", "medium", "high"]]
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.WEB_SEARCH]
        user_location: Optional[WebSearchApproximateLocation]

        @overload
        def __init__(
                self, 
                *, 
                custom_search_configuration: Optional[WebSearchConfiguration] = ..., 
                description: Optional[str] = ..., 
                external_web_access: Optional[bool] = ..., 
                filters: Optional[WebSearchToolFilters] = ..., 
                name: Optional[str] = ..., 
                search_context_size: Optional[Literal[low, medium, high]] = ..., 
                tool_configs: Optional[dict[str, ToolConfig]] = ..., 
                user_location: Optional[WebSearchApproximateLocation] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WeeklyRecurrenceSchedule(RecurrenceSchedule, discriminator='Weekly'):
        days_of_week: list[Union[str, DayOfWeek]]
        type: Literal[RecurrenceType.WEEKLY]

        @overload
        def __init__(
                self, 
                *, 
                days_of_week: list[Union[str, DayOfWeek]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WorkIQPreviewTool(Tool, discriminator='work_iq_preview'):
        project_connection_id: str
        type: Literal[ToolType.WORK_IQ_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                project_connection_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WorkIQPreviewToolboxTool(ToolboxTool, discriminator='work_iq_preview'):
        description: str
        name: str
        project_connection_id: str
        tool_configs: dict[str, ToolConfig]
        type: Literal[ToolboxToolType.WORK_IQ_PREVIEW]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                project_connection_id: str, 
                tool_configs: Optional[dict[str, ToolConfig]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.ai.projects.models.WorkflowAgentDefinition(AgentDefinition, discriminator='workflow'):
        kind: Literal[AgentKind.WORKFLOW]
        rai_config: RaiConfig
        workflow: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                rai_config: Optional[RaiConfig] = ..., 
                workflow: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.ai.projects.operations

    class azure.ai.projects.operations.AgentInsightMonitorsOperations(AgentInsightMonitorsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_run(
                self, 
                monitor_id: str, 
                *, 
                content_type: str = "application/json", 
                lookback_hours: Optional[float] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AgentInsightRunLROPoller: ...

        @overload
        def begin_create_run(
                self, 
                monitor_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AgentInsightRunLROPoller: ...

        @overload
        def begin_create_run(
                self, 
                monitor_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AgentInsightRunLROPoller: ...

        @distributed_trace
        def cancel_run(
                self, 
                monitor_id: str, 
                run_id: str, 
                **kwargs: Any
            ) -> AgentInsightRun: ...

        @overload
        def create(
                self, 
                *, 
                agent_name: str, 
                content_type: str = "application/json", 
                enabled: Optional[bool] = ..., 
                model_deployment_name: str, 
                priorities: Optional[AgentInsightPriorities] = ..., 
                run_interval_hours: Optional[float] = ..., 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        def create(
                self, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        def create(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @distributed_trace
        def delete(
                self, 
                monitor_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                monitor_id: str, 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @distributed_trace
        def get_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                *, 
                include_details: Optional[bool] = ..., 
                **kwargs: Any
            ) -> AgentInsight: ...

        @distributed_trace
        def get_run(
                self, 
                monitor_id: str, 
                run_id: str, 
                **kwargs: Any
            ) -> AgentInsightRun: ...

        @distributed_trace
        def list(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentInsightMonitorListItem]: ...

        @distributed_trace
        def list_insights(
                self, 
                monitor_id: str, 
                *, 
                before: Optional[str] = ..., 
                categories: Optional[List[str]] = ..., 
                include_details: Optional[bool] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                severities: Optional[List[Union[str, AgentInsightSeverity]]] = ..., 
                statuses: Optional[List[Union[str, AgentInsightStatus]]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentInsight]: ...

        @distributed_trace
        def list_runs(
                self, 
                monitor_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, JobStatus]] = ..., 
                trigger: Optional[Union[str, AgentInsightRunTrigger]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentInsightRun]: ...

        @distributed_trace
        def reset(
                self, 
                monitor_id: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        def update(
                self, 
                monitor_id: str, 
                *, 
                content_type: str = "application/merge-patch+json", 
                enabled: Optional[bool] = ..., 
                model_deployment_name: Optional[str] = ..., 
                priorities: Optional[AgentInsightPriorities] = ..., 
                run_interval_hours: Optional[float] = ..., 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        def update(
                self, 
                monitor_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        def update(
                self, 
                monitor_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsightMonitor: ...

        @overload
        def update_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                *, 
                content_type: str = "application/merge-patch+json", 
                status: Optional[Union[str, AgentInsightStatus]] = ..., 
                **kwargs: Any
            ) -> AgentInsight: ...

        @overload
        def update_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsight: ...

        @overload
        def update_insight(
                self, 
                monitor_id: str, 
                insight_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentInsight: ...


    class azure.ai.projects.operations.AgentsOperations(GeneratedAgentsOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_optimization_job(
                self, 
                job: AgentOptimizationJob, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AgentOptimizationLROPoller: ...

        @overload
        def begin_create_optimization_job(
                self, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AgentOptimizationLROPoller: ...

        @overload
        def begin_create_optimization_job(
                self, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AgentOptimizationLROPoller: ...

        @distributed_trace
        def cancel_optimization_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationJob: ...

        @distributed_trace
        def create_from_prompt(
                self, 
                body: GenerateAgentRequest, 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        def create_session(
                self, 
                agent_name: str, 
                *, 
                agent_session_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                version_indicator: VersionIndicator, 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @overload
        def create_session(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @overload
        def create_session(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @overload
        def create_version(
                self, 
                agent_name: str, 
                *, 
                blueprint_reference: Optional[AgentBlueprintReference] = ..., 
                content_type: str = "application/json", 
                definition: AgentDefinition, 
                description: Optional[str] = ..., 
                draft: Optional[bool] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        def create_version(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        def create_version(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @distributed_trace
        def create_version_from_code(
                self, 
                agent_name: str, 
                *, 
                code: IO[bytes], 
                code_zip_sha256: Optional[str] = ..., 
                definition: HostedAgentDefinition, 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        def create_version_from_manifest(
                self, 
                agent_name: str, 
                *, 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                manifest_id: str, 
                metadata: Optional[dict[str, str]] = ..., 
                parameter_values: dict[str, Any], 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        def create_version_from_manifest(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @overload
        def create_version_from_manifest(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @distributed_trace
        def delete(
                self, 
                agent_name: str, 
                *, 
                force: Optional[bool] = ..., 
                **kwargs: Any
            ) -> DeleteAgentResponse: ...

        @distributed_trace
        def delete_optimization_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_session(
                self, 
                agent_name: str, 
                session_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                *, 
                path: str, 
                recursive: Optional[bool] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_version(
                self, 
                agent_name: str, 
                agent_version: str, 
                *, 
                force: Optional[bool] = ..., 
                **kwargs: Any
            ) -> DeleteAgentVersionResponse: ...

        @distributed_trace
        def disable(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def download_code(
                self, 
                agent_name: str, 
                *, 
                agent_version: Optional[str] = ..., 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def download_optimization_job_file(
                self, 
                job_id: str, 
                *, 
                candidate_id: Optional[str] = ..., 
                path: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def download_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                *, 
                path: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def enable(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        def estimate_optimization_job(
                self, 
                inputs: AgentOptimizationEstimateInputs, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentOptimizationEstimateResult: ...

        @overload
        def estimate_optimization_job(
                self, 
                inputs: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentOptimizationEstimateResult: ...

        @overload
        def estimate_optimization_job(
                self, 
                inputs: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AgentOptimizationEstimateResult: ...

        @distributed_trace
        def get(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> AgentDetails: ...

        @distributed_trace
        def get_authorization(
                self, 
                agent_name: str, 
                connection: str, 
                **kwargs: Any
            ) -> ConnectionAuthorization: ...

        @overload
        def get_microsoft365_package(
                self, 
                agent_name: str, 
                *, 
                access_boundaries: Optional[List[Union[str, ActivityProtocolAccessBoundary]]] = ..., 
                agent_display_name: Optional[str] = ..., 
                app_version: Optional[str] = ..., 
                bot_service_arm_id: Optional[str] = ..., 
                can_respond_without_mention: Optional[bool] = ..., 
                color_icon_base64: Optional[str] = ..., 
                content_type: str = "application/json", 
                developer_name: Optional[str] = ..., 
                developer_website_url: Optional[str] = ..., 
                full_description: Optional[str] = ..., 
                optional_permission_scopes: Optional[List[Microsoft365PermissionScopes]] = ..., 
                outline_icon_base64: Optional[str] = ..., 
                privacy_url: Optional[str] = ..., 
                publish_as_autopilot: Optional[bool] = ..., 
                publish_scope: Union[str, Microsoft365PublishScope], 
                short_description: Optional[str] = ..., 
                terms_of_use_url: Optional[str] = ..., 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @overload
        def get_microsoft365_package(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @overload
        def get_microsoft365_package(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def get_microsoft365_publish_defaults(
                self, 
                agent_name: str, 
                *, 
                publish_as_digital_worker: Optional[bool] = ..., 
                **kwargs: Any
            ) -> Microsoft365PublishDefaults: ...

        @distributed_trace
        def get_optimization_candidate(
                self, 
                job_id: str, 
                candidate_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationCandidate: ...

        @distributed_trace
        def get_optimization_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationJob: ...

        @distributed_trace
        def get_session(
                self, 
                agent_name: str, 
                session_id: str, 
                **kwargs: Any
            ) -> AgentSessionResource: ...

        @distributed_trace
        def get_session_log_stream(
                self, 
                agent_name: str, 
                agent_version: str, 
                session_id: str, 
                **kwargs: Any
            ) -> SessionLogEvent: ...

        @distributed_trace
        def get_version(
                self, 
                agent_name: str, 
                agent_version: str, 
                **kwargs: Any
            ) -> AgentVersionDetails: ...

        @distributed_trace
        def grant_authorization(
                self, 
                agent_name: str, 
                connection: str, 
                **kwargs: Any
            ) -> ConnectionAuthorization: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                kind: Optional[Union[str, AgentKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentDetails]: ...

        @distributed_trace
        def list_optimization_candidates(
                self, 
                job_id: str, 
                *, 
                before: Optional[str] = ..., 
                expand: Optional[List[Union[str, AgentOptimizationCandidateExpand]]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentOptimizationCandidate]: ...

        @distributed_trace
        def list_optimization_jobs(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, JobStatus]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentOptimizationJob]: ...

        @distributed_trace
        def list_session_files(
                self, 
                agent_name: str, 
                session_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                path: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SessionDirectoryEntry]: ...

        @distributed_trace
        def list_sessions(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentSessionResource]: ...

        @distributed_trace
        def list_versions(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                include_drafts: Optional[bool] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AgentVersionDetails]: ...

        @distributed_trace
        def promote_optimization_candidate(
                self, 
                job_id: str, 
                candidate_id: str, 
                **kwargs: Any
            ) -> AgentOptimizationCandidate: ...

        @overload
        def publish_to_microsoft365(
                self, 
                agent_name: str, 
                *, 
                access_boundaries: Optional[List[Union[str, ActivityProtocolAccessBoundary]]] = ..., 
                agent_display_name: Optional[str] = ..., 
                app_version: Optional[str] = ..., 
                bot_service_arm_id: Optional[str] = ..., 
                can_respond_without_mention: Optional[bool] = ..., 
                color_icon_base64: Optional[str] = ..., 
                content_type: str = "application/json", 
                developer_name: Optional[str] = ..., 
                developer_website_url: Optional[str] = ..., 
                full_description: Optional[str] = ..., 
                optional_permission_scopes: Optional[List[Microsoft365PermissionScopes]] = ..., 
                outline_icon_base64: Optional[str] = ..., 
                privacy_url: Optional[str] = ..., 
                publish_as_autopilot: Optional[bool] = ..., 
                publish_scope: Union[str, Microsoft365PublishScope], 
                short_description: Optional[str] = ..., 
                terms_of_use_url: Optional[str] = ..., 
                **kwargs: Any
            ) -> Microsoft365PublishResult: ...

        @overload
        def publish_to_microsoft365(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Microsoft365PublishResult: ...

        @overload
        def publish_to_microsoft365(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Microsoft365PublishResult: ...

        @distributed_trace
        def revoke_authorization(
                self, 
                agent_name: str, 
                connection: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def stop_session(
                self, 
                agent_name: str, 
                session_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def unpublish_from_microsoft365(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        def update_details(
                self, 
                agent_name: str, 
                *, 
                agent_card: Optional[AgentCard] = ..., 
                agent_endpoint: Optional[AgentEndpointConfig] = ..., 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        def update_details(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        def update_details(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> AgentDetails: ...

        @overload
        def upload_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                content: bytes, 
                *, 
                content_type: str = "application/octet-stream", 
                path: str, 
                **kwargs: Any
            ) -> SessionFileWriteResult: ...

        @overload
        def upload_session_file(
                self, 
                agent_name: str, 
                session_id: str, 
                content: IO[bytes], 
                *, 
                content_type: str = "application/octet-stream", 
                path: str, 
                **kwargs: Any
            ) -> SessionFileWriteResult: ...


    class azure.ai.projects.operations.BetaEvaluationTaxonomiesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create(
                self, 
                name: str, 
                taxonomy: EvaluationTaxonomy, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        def create(
                self, 
                name: str, 
                taxonomy: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        def create(
                self, 
                name: str, 
                taxonomy: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @distributed_trace
        def list(
                self, 
                *, 
                input_name: Optional[str] = ..., 
                input_type: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluationTaxonomy]: ...

        @overload
        def update(
                self, 
                name: str, 
                taxonomy: EvaluationTaxonomy, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        def update(
                self, 
                name: str, 
                taxonomy: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...

        @overload
        def update(
                self, 
                name: str, 
                taxonomy: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationTaxonomy: ...


    class azure.ai.projects.operations.BetaInsightsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def generate(
                self, 
                insight: Insight, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Insight: ...

        @overload
        def generate(
                self, 
                insight: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Insight: ...

        @overload
        def generate(
                self, 
                insight: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Insight: ...

        @distributed_trace
        def get(
                self, 
                insight_id: str, 
                *, 
                include_coordinates: Optional[bool] = ..., 
                **kwargs: Any
            ) -> Insight: ...

        @distributed_trace
        def list(
                self, 
                *, 
                agent_name: Optional[str] = ..., 
                eval_id: Optional[str] = ..., 
                include_coordinates: Optional[bool] = ..., 
                run_id: Optional[str] = ..., 
                type: Optional[Union[str, InsightType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Insight]: ...


    class azure.ai.projects.operations.BetaLive:

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...

        def connect(
                self, 
                *, 
                agent_name: str, 
                agent_version: Optional[str] = ..., 
                api_version: Optional[str] = ..., 
                connection_url: Optional[str] = ..., 
                credential_scopes: Optional[list[str]] = ..., 
                extra_headers: Optional[Mapping[str, str]] = ..., 
                extra_query: Optional[Mapping[str, str]] = ..., 
                store: Optional[bool] = ..., 
                structured_inputs: Optional[Mapping[str, Any]] = ..., 
                **kwargs: Any
            ) -> BetaLiveConnectionManager: ...


    class azure.ai.projects.operations.BetaLiveConnection(_BaseWebSocketConnection[LiveServerEvent, LiveClientEvent]): implements ContextManager 
        property closed: bool    # Read-only

        def __init__(self, connection: ClientConnection) -> None: ...

        def __iter__(self) -> Iterator[LiveServerEvent]: ...

        def __repr__(self) -> str: ...

        def close(
                self, 
                *, 
                code: int = 1000, 
                reason: str = ""
            ) -> None: ...

        def recv(
                self, 
                *, 
                timeout: Optional[float] = ...
            ) -> LiveServerEvent: ...

        def send(self, event: LiveClientEvent) -> None: ...


    class azure.ai.projects.operations.BetaLiveConnectionManager(_BaseWebSocketConnectionManager[BetaLiveConnection]): implements ContextManager 

        def __init__(
                self, 
                *, 
                agent_version: Optional[str] = ..., 
                store: Optional[bool] = ..., 
                **kwargs: Any
            ) -> None: ...

        def enter(self) -> BetaLiveConnection: ...


    class azure.ai.projects.operations.BetaMemoryStoresOperations(GenerateBetaMemoryStoresOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_update_memories(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                items: Optional[Union[str, ResponseInputParam]] = ..., 
                previous_update_id: Optional[str] = ..., 
                scope: str, 
                update_delay: Optional[int] = ..., 
                **kwargs: Any
            ) -> UpdateMemoriesLROPoller: ...

        @overload
        def begin_update_memories(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpdateMemoriesLROPoller: ...

        @overload
        def begin_update_memories(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpdateMemoriesLROPoller: ...

        @overload
        def create(
                self, 
                *, 
                content_type: str = "application/json", 
                definition: MemoryStoreDefinition, 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                name: str, 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        def create(
                self, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        def create(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        def create_memory(
                self, 
                name: str, 
                *, 
                content: str, 
                content_type: str = "application/json", 
                kind: Union[str, MemoryItemKind], 
                scope: str, 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        def create_memory(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        def create_memory(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> DeleteMemoryStoreResult: ...

        @distributed_trace
        def delete_memory(
                self, 
                name: str, 
                memory_id: str, 
                **kwargs: Any
            ) -> DeleteMemoryResult: ...

        @overload
        def delete_scope(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                scope: str, 
                **kwargs: Any
            ) -> MemoryStoreDeleteScopeResult: ...

        @overload
        def delete_scope(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDeleteScopeResult: ...

        @overload
        def delete_scope(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDeleteScopeResult: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @distributed_trace
        def get_memory(
                self, 
                name: str, 
                memory_id: str, 
                **kwargs: Any
            ) -> MemoryItem: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[MemoryStoreDetails]: ...

        @overload
        def list_memories(
                self, 
                name: str, 
                *, 
                before: Optional[str] = ..., 
                content_type: str = "application/json", 
                kind: Optional[Union[str, MemoryItemKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                scope: str, 
                **kwargs: Any
            ) -> ItemPaged[MemoryItem]: ...

        @overload
        def list_memories(
                self, 
                name: str, 
                body: JSON, 
                *, 
                before: Optional[str] = ..., 
                content_type: str = "application/json", 
                kind: Optional[Union[str, MemoryItemKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[MemoryItem]: ...

        @overload
        def list_memories(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                before: Optional[str] = ..., 
                content_type: str = "application/json", 
                kind: Optional[Union[str, MemoryItemKind]] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[MemoryItem]: ...

        @overload
        def search_memories(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                items: Optional[Union[str, ResponseInputParam]] = ..., 
                options: Optional[MemorySearchOptions] = ..., 
                previous_search_id: Optional[str] = ..., 
                scope: str, 
                **kwargs: Any
            ) -> MemoryStoreSearchResult: ...

        @overload
        def search_memories(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreSearchResult: ...

        @overload
        def search_memories(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreSearchResult: ...

        @overload
        def update(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        def update(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        def update(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryStoreDetails: ...

        @overload
        def update_memory(
                self, 
                name: str, 
                memory_id: str, 
                *, 
                content: str, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        def update_memory(
                self, 
                name: str, 
                memory_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...

        @overload
        def update_memory(
                self, 
                name: str, 
                memory_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MemoryItem: ...


    class azure.ai.projects.operations.BetaModelsOperations(BetaModelsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create(
                self, 
                *, 
                azcopy_path: Optional[str] = ..., 
                base_model: Optional[str] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                polling_interval: float = 2.0, 
                polling_timeout: float = 300.0, 
                source: Union[str, PathLike[str]], 
                tags: Optional[dict[str, str]] = ..., 
                version: str, 
                wait_for_commit: Literal[True] = True, 
                weight_type: Optional[str] = ..., 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        def create(
                self, 
                *, 
                azcopy_path: Optional[str] = ..., 
                base_model: Optional[str] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                polling_interval: float = 2.0, 
                polling_timeout: float = 300.0, 
                source: Union[str, PathLike[str]], 
                tags: Optional[dict[str, str]] = ..., 
                version: str, 
                wait_for_commit: Literal[False], 
                weight_type: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        def get_credentials(
                self, 
                name: str, 
                version: str, 
                credential_request: ModelCredentialRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @overload
        def get_credentials(
                self, 
                name: str, 
                version: str, 
                credential_request: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @overload
        def get_credentials(
                self, 
                name: str, 
                version: str, 
                credential_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[ModelVersion]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                **kwargs: Any
            ) -> ItemPaged[ModelVersion]: ...

        @overload
        def pending_create_version(
                self, 
                name: str, 
                version: str, 
                model_version: ModelVersion, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> CreateAsyncResponse: ...

        @overload
        def pending_create_version(
                self, 
                name: str, 
                version: str, 
                model_version: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> CreateAsyncResponse: ...

        @overload
        def pending_create_version(
                self, 
                name: str, 
                version: str, 
                model_version: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> CreateAsyncResponse: ...

        @overload
        def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: ModelPendingUploadRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ModelPendingUploadResponse: ...

        @overload
        def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ModelPendingUploadResponse: ...

        @overload
        def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ModelPendingUploadResponse: ...

        @overload
        def update(
                self, 
                name: str, 
                version: str, 
                model_version_update: UpdateModelVersionRequest, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        def update(
                self, 
                name: str, 
                version: str, 
                model_version_update: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> ModelVersion: ...

        @overload
        def update(
                self, 
                name: str, 
                version: str, 
                model_version_update: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> ModelVersion: ...


    class azure.ai.projects.operations.BetaOperations(GeneratedBetaOperations):
        evaluation_taxonomies: BetaEvaluationTaxonomiesOperations
        insights: BetaInsightsOperations
        memory_stores: BetaMemoryStoresOperations
        models: BetaModelsOperations
        red_teams: BetaRedTeamsOperations
        routines: BetaRoutinesOperations
        schedules: BetaSchedulesOperations
        training_jobs: BetaTrainingJobsOperations
        voice_agents: BetaVoiceAgentsOperations

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.operations.BetaRedTeamsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create(
                self, 
                red_team: RedTeam, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> RedTeam: ...

        @overload
        def create(
                self, 
                red_team: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> RedTeam: ...

        @overload
        def create(
                self, 
                red_team: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> RedTeam: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> RedTeam: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[RedTeam]: ...


    class azure.ai.projects.operations.BetaRoutinesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                routine_name: str, 
                *, 
                action: Optional[RoutineAction] = ..., 
                authorization: Optional[RoutineAuthorization] = ..., 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                enabled: Optional[bool] = ..., 
                triggers: Optional[dict[str, RoutineTrigger]] = ..., 
                **kwargs: Any
            ) -> Routine: ...

        @overload
        def create_or_update(
                self, 
                routine_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Routine: ...

        @overload
        def create_or_update(
                self, 
                routine_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Routine: ...

        @distributed_trace
        def delete(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def disable(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> Routine: ...

        @overload
        def dispatch(
                self, 
                routine_name: str, 
                *, 
                content_type: str = "application/json", 
                payload: Optional[RoutineDispatchPayload] = ..., 
                **kwargs: Any
            ) -> DispatchRoutineResult: ...

        @overload
        def dispatch(
                self, 
                routine_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DispatchRoutineResult: ...

        @overload
        def dispatch(
                self, 
                routine_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> DispatchRoutineResult: ...

        @distributed_trace
        def enable(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> Routine: ...

        @distributed_trace
        def get(
                self, 
                routine_name: str, 
                **kwargs: Any
            ) -> Routine: ...

        @distributed_trace
        def list(
                self, 
                *, 
                after: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Routine]: ...

        @distributed_trace
        def list_runs(
                self, 
                routine_name: str, 
                *, 
                after: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[RoutineRun]: ...


    class azure.ai.projects.operations.BetaSchedulesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                schedule_id: str, 
                schedule: Schedule, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Schedule: ...

        @overload
        def create_or_update(
                self, 
                schedule_id: str, 
                schedule: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Schedule: ...

        @overload
        def create_or_update(
                self, 
                schedule_id: str, 
                schedule: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Schedule: ...

        @distributed_trace
        def delete(
                self, 
                schedule_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                schedule_id: str, 
                **kwargs: Any
            ) -> Schedule: ...

        @distributed_trace
        def get_run(
                self, 
                schedule_id: str, 
                run_id: str, 
                **kwargs: Any
            ) -> ScheduleRun: ...

        @distributed_trace
        def list(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                type: Optional[Union[str, ScheduleTaskType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Schedule]: ...

        @distributed_trace
        def list_runs(
                self, 
                schedule_id: str, 
                *, 
                enabled: Optional[bool] = ..., 
                type: Optional[Union[str, ScheduleTaskType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[ScheduleRun]: ...


    class azure.ai.projects.operations.BetaTrainingJobsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def cancel(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                training_job: TrainingJob, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TrainingJob: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                training_job: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TrainingJob: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                training_job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TrainingJob: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> TrainingJob: ...

        @distributed_trace
        def get_artifact_content_information(
                self, 
                name: str, 
                *, 
                path: str, 
                **kwargs: Any
            ) -> TrainingJobArtifactContentInformation: ...

        @distributed_trace
        def list(
                self, 
                *, 
                job_type: Optional[Union[str, TrainingJobType]] = ..., 
                list_view_type: Optional[Union[str, TrainingJobListViewType]] = ..., 
                properties: Optional[str] = ..., 
                tag: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TrainingJob]: ...

        @distributed_trace
        def list_artifacts(
                self, 
                name: str, 
                *, 
                max_page_size: Optional[int] = ..., 
                path: Optional[str] = ..., 
                skip_token: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TrainingJobArtifact]: ...


    class azure.ai.projects.operations.BetaVoiceAgentsLiveConversationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def delete(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def download_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def download_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def get(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceAgentLiveConversation: ...

        @distributed_trace
        def get_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceRecording: ...

        @distributed_trace
        def get_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceAudioItem: ...

        @distributed_trace
        def get_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceAgentLiveConversationItem: ...

        @distributed_trace
        def list(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[VoiceAgentLiveConversation]: ...

        @distributed_trace
        def list_items(
                self, 
                agent_name: str, 
                conversation_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[VoiceAgentLiveConversationItem]: ...


    class azure.ai.projects.operations.BetaVoiceAgentsOperations(GeneratedBetaVoiceAgentsOperations):
        live: BetaLive
        live_conversations: BetaVoiceAgentsLiveConversationsOperations
        telephony: BetaVoiceAgentsTelephonyOperations

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.operations.BetaVoiceAgentsTelephonyOperations(GeneratedBetaVoiceAgentsTelephonyOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        def begin_cancel(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LROPoller[TelephonyCampaign]: ...

        @overload
        def begin_create(
                self, 
                agent_name: str, 
                campaign_name: str, 
                campaign: TelephonyCampaign, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LROPoller[TelephonyCampaign]: ...

        @overload
        def begin_create(
                self, 
                agent_name: str, 
                campaign_name: str, 
                campaign: JSON, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LROPoller[TelephonyCampaign]: ...

        @overload
        def begin_create(
                self, 
                agent_name: str, 
                campaign_name: str, 
                campaign: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LROPoller[TelephonyCampaign]: ...

        def begin_delete(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def get(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> TelephonyCampaign: ...

        @distributed_trace
        def get_operation(
                self, 
                agent_name: str, 
                campaign_name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> TelephonyCampaignOperation: ...

        @distributed_trace
        def list(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, TelephonyCampaignStatus]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TelephonyCampaign]: ...

        @distributed_trace
        def list_validation_errors(
                self, 
                agent_name: str, 
                campaign_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TelephonyCampaignValidationError]: ...


    class azure.ai.projects.operations.ConnectionsOperations(ConnectionsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                *, 
                include_credentials: Optional[bool] = False, 
                **kwargs: Any
            ) -> Connection: ...

        @distributed_trace
        def get_default(
                self, 
                connection_type: Union[str, ConnectionType], 
                *, 
                include_credentials: Optional[bool] = False, 
                **kwargs: Any
            ) -> Connection: ...

        @distributed_trace
        def list(
                self, 
                *, 
                connection_type: Optional[Union[str, ConnectionType]] = ..., 
                default_connection: Optional[bool] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Connection]: ...


    class azure.ai.projects.operations.DatasetsOperations(_DatasetsOperationsWithGeneration):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_generation_job(
                self, 
                job: DataGenerationJobInputs, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> DatasetGenerationLROPoller: ...

        @overload
        def begin_create_generation_job(
                self, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> DatasetGenerationLROPoller: ...

        @overload
        def begin_create_generation_job(
                self, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> DatasetGenerationLROPoller: ...

        @distributed_trace
        def cancel_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> DataGenerationJob: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                version: str, 
                dataset_version: DatasetVersion, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                version: str, 
                dataset_version: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                version: str, 
                dataset_version: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> DatasetVersion: ...

        @distributed_trace
        def get_credentials(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> DatasetCredential: ...

        @distributed_trace
        def get_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> DataGenerationJob: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[DatasetVersion]: ...

        @distributed_trace
        def list_generation_jobs(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[DataGenerationJob]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                **kwargs: Any
            ) -> ItemPaged[DatasetVersion]: ...

        @overload
        def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: PendingUploadRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PendingUploadResponse: ...

        @overload
        def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PendingUploadResponse: ...

        @overload
        def pending_upload(
                self, 
                name: str, 
                version: str, 
                pending_upload_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PendingUploadResponse: ...

        @distributed_trace
        def upload_file(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                file_path: str, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> FileDatasetVersion: ...

        @distributed_trace
        def upload_folder(
                self, 
                *, 
                connection_name: Optional[str] = ..., 
                file_pattern: Optional[Pattern] = ..., 
                folder: str, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> FolderDatasetVersion: ...


    class azure.ai.projects.operations.DeploymentsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> Deployment: ...

        @distributed_trace
        def list(
                self, 
                *, 
                deployment_type: Optional[Union[str, DeploymentType]] = ..., 
                model_name: Optional[str] = ..., 
                model_publisher: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Deployment]: ...


    class azure.ai.projects.operations.EvaluationRulesOperations(GeneratedEvaluationRulesOperations):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                id: str, 
                evaluation_rule: EvaluationRule, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @overload
        def create_or_update(
                self, 
                id: str, 
                evaluation_rule: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @overload
        def create_or_update(
                self, 
                id: str, 
                evaluation_rule: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @distributed_trace
        def delete(
                self, 
                id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                id: str, 
                **kwargs: Any
            ) -> EvaluationRule: ...

        @distributed_trace
        def list(
                self, 
                *, 
                action_type: Optional[Union[str, EvaluationRuleActionType]] = ..., 
                agent_name: Optional[str] = ..., 
                enabled: Optional[bool] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluationRule]: ...


    class azure.ai.projects.operations.EvaluatorsOperations(EvaluatorsOperationsGenerated):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_generation_job(
                self, 
                job: EvaluatorGenerationInputs, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> EvaluatorGenerationLROPoller: ...

        @overload
        def begin_create_generation_job(
                self, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> EvaluatorGenerationLROPoller: ...

        @overload
        def begin_create_generation_job(
                self, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                operation_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> EvaluatorGenerationLROPoller: ...

        @distributed_trace
        def cancel_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> EvaluatorGenerationJob: ...

        @overload
        def create_version(
                self, 
                name: str, 
                evaluator_version: EvaluatorVersion, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        def create_version(
                self, 
                name: str, 
                evaluator_version: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        def create_version(
                self, 
                name: str, 
                evaluator_version: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @distributed_trace
        def delete_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get_generation_job(
                self, 
                job_id: str, 
                **kwargs: Any
            ) -> EvaluatorGenerationJob: ...

        @distributed_trace
        def get_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @distributed_trace
        def list(
                self, 
                *, 
                limit: Optional[int] = ..., 
                type: Optional[Union[Literal[builtin], Literal[custom], Literal[all], str]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluatorVersion]: ...

        @distributed_trace
        def list_generation_jobs(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluatorGenerationJob]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                *, 
                limit: Optional[int] = ..., 
                type: Optional[Union[Literal[builtin], Literal[custom], Literal[all], str]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluatorVersion]: ...

        @overload
        def update_version(
                self, 
                name: str, 
                version: str, 
                evaluator_version: EvaluatorVersion, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        def update_version(
                self, 
                name: str, 
                version: str, 
                evaluator_version: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...

        @overload
        def update_version(
                self, 
                name: str, 
                version: str, 
                evaluator_version: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> EvaluatorVersion: ...


    class azure.ai.projects.operations.IndexesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                version: str, 
                index: Index, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> Index: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                version: str, 
                index: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> Index: ...

        @overload
        def create_or_update(
                self, 
                name: str, 
                version: str, 
                index: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> Index: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> Index: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[Index]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                **kwargs: Any
            ) -> ItemPaged[Index]: ...


    class azure.ai.projects.operations.Realtime:

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...

        def connect(
                self, 
                *, 
                agent_name: str, 
                agent_session_id: Optional[str] = ..., 
                api_version: Optional[str] = ..., 
                connection_url: Optional[str] = ..., 
                credential_scopes: Optional[List[str]] = ..., 
                extra_headers: Optional[Mapping[str, str]] = ..., 
                extra_query: Optional[Mapping[str, str]] = ..., 
                structured_inputs: Optional[Mapping[str, Any]] = ..., 
                transport: Optional[Union[str, VoiceAgentTransport]] = ..., 
                **kwargs: Any
            ) -> RealtimeConnectionManager: ...


    class azure.ai.projects.operations.RealtimeConnection(_BaseWebSocketConnection[ServerEvent, ClientEvent]): implements ContextManager 
        property closed: bool    # Read-only

        def __init__(self, connection: ClientConnection) -> None: ...

        def __iter__(self) -> Iterator[ServerEvent]: ...

        def __repr__(self) -> str: ...

        def close(
                self, 
                *, 
                code: int = 1000, 
                reason: str = ""
            ) -> None: ...

        def recv(
                self, 
                *, 
                timeout: Optional[float] = ...
            ) -> ServerEvent: ...

        def send(self, event: ClientEvent) -> None: ...


    class azure.ai.projects.operations.RealtimeConnectionManager(_BaseWebSocketConnectionManager[RealtimeConnection]): implements ContextManager 

        def __init__(
                self, 
                *, 
                agent_name: str, 
                agent_session_id: Optional[str] = ..., 
                allow_preview: bool = False, 
                api_version: str, 
                connection_url: Optional[str] = ..., 
                credential: TokenCredential, 
                credential_scopes: List[str], 
                endpoint: str, 
                extra_headers: Optional[Mapping[str, str]] = ..., 
                extra_query: Optional[Mapping[str, str]] = ..., 
                structured_inputs: Optional[Mapping[str, Any]] = ..., 
                transport: Optional[Union[str, VoiceAgentTransport]] = ..., 
                **kwargs: Any
            ) -> None: ...

        def enter(self) -> RealtimeConnection: ...


    class azure.ai.projects.operations.SkillsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                default: Optional[bool] = ..., 
                inline_content: Optional[SkillInlineContent] = ..., 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        def create(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        def create(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        def create_from_files(
                self, 
                name: str, 
                content: CreateSkillVersionFromFilesBody, 
                **kwargs: Any
            ) -> SkillVersion: ...

        @overload
        def create_from_files(
                self, 
                name: str, 
                content: JSON, 
                **kwargs: Any
            ) -> SkillVersion: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> DeleteSkillResult: ...

        @distributed_trace
        def delete_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> DeleteSkillVersionResult: ...

        @distributed_trace
        def download(
                self, 
                name: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def download_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SkillDetails: ...

        @distributed_trace
        def get_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> SkillVersion: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SkillDetails]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SkillVersion]: ...

        @overload
        def update(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                default_version: str, 
                **kwargs: Any
            ) -> SkillDetails: ...

        @overload
        def update(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillDetails: ...

        @overload
        def update(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SkillDetails: ...


    class azure.ai.projects.operations.TelemetryOperations:

        def __init__(self, outer_instance: AIProjectClient) -> None: ...

        @distributed_trace
        def get_application_insights_connection_string(self) -> str: ...


    class azure.ai.projects.operations.ToolboxesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_version(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                description: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ..., 
                policies: Optional[ToolboxPolicies] = ..., 
                skills: Optional[List[ToolboxSkill]] = ..., 
                tools: List[ToolboxTool], 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @overload
        def create_version(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @overload
        def create_version(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @distributed_trace
        def delete(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                name: str, 
                **kwargs: Any
            ) -> ToolboxObject: ...

        @distributed_trace
        def get_version(
                self, 
                name: str, 
                version: str, 
                **kwargs: Any
            ) -> ToolboxVersionObject: ...

        @distributed_trace
        def invoke_latest_toolbox_mcp(
                self, 
                name: str, 
                request: dict[str, Any], 
                **kwargs: Any
            ) -> Any: ...

        @distributed_trace
        def list(
                self, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[ToolboxObject]: ...

        @distributed_trace
        def list_versions(
                self, 
                name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[ToolboxVersionObject]: ...

        @overload
        def update(
                self, 
                name: str, 
                *, 
                content_type: str = "application/json", 
                default_version: str, 
                **kwargs: Any
            ) -> ToolboxObject: ...

        @overload
        def update(
                self, 
                name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxObject: ...

        @overload
        def update(
                self, 
                name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ToolboxObject: ...


    class azure.ai.projects.operations.VoiceAgentsConversationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def delete(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def download_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def download_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def download_generated_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> Iterator[bytes]: ...

        @distributed_trace
        def get(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceConversation: ...

        @distributed_trace
        def get_audio(
                self, 
                agent_name: str, 
                conversation_id: str, 
                **kwargs: Any
            ) -> VoiceRecording: ...

        @distributed_trace
        def get_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceAudioItem: ...

        @distributed_trace
        def get_generated_audio_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> VoiceGeneratedAudioItem: ...

        @distributed_trace
        def get_item(
                self, 
                agent_name: str, 
                conversation_id: str, 
                item_id: str, 
                **kwargs: Any
            ) -> RealtimeConversationItem: ...

        @distributed_trace
        def get_response(
                self, 
                agent_name: str, 
                conversation_id: str, 
                response_id: str, 
                **kwargs: Any
            ) -> VoiceResponse: ...

        @distributed_trace
        def list(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[VoiceConversation]: ...

        @distributed_trace
        def list_items(
                self, 
                agent_name: str, 
                conversation_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[RealtimeConversationItem]: ...

        @distributed_trace
        def list_response_items(
                self, 
                agent_name: str, 
                conversation_id: str, 
                response_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[RealtimeConversationItem]: ...

        @distributed_trace
        def list_responses(
                self, 
                agent_name: str, 
                conversation_id: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[VoiceResponse]: ...


    class azure.ai.projects.operations.VoiceAgentsOperations(GeneratedVoiceAgentsOperations):
        conversations: VoiceAgentsConversationsOperations
        realtime: Realtime
        telephony: VoiceAgentsTelephonyOperations

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.ai.projects.operations.VoiceAgentsTelephonyOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def cancel_call_job(
                self, 
                agent_name: str, 
                call_job_id: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @overload
        def create_binding(
                self, 
                agent_name: str, 
                binding: TelephonyBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        def create_binding(
                self, 
                agent_name: str, 
                binding: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        def create_binding(
                self, 
                agent_name: str, 
                binding: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        def create_call_job(
                self, 
                agent_name: str, 
                job: TelephonyCallJobCreate, 
                *, 
                content_type: str = "application/json", 
                idempotency_key: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @overload
        def create_call_job(
                self, 
                agent_name: str, 
                job: JSON, 
                *, 
                content_type: str = "application/json", 
                idempotency_key: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @overload
        def create_call_job(
                self, 
                agent_name: str, 
                job: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                idempotency_key: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @distributed_trace
        def delete_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                *, 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_call_job(
                self, 
                agent_name: str, 
                call_job_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def end_call(
                self, 
                agent_name: str, 
                call_id: str, 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @distributed_trace
        def get_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @distributed_trace
        def get_call(
                self, 
                agent_name: str, 
                call_id: str, 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @distributed_trace
        def get_call_job(
                self, 
                agent_name: str, 
                call_job_id: str, 
                **kwargs: Any
            ) -> TelephonyCallJob: ...

        @distributed_trace
        def get_transfer_targets(
                self, 
                agent_name: str, 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @distributed_trace
        def list_bindings(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                provider: Optional[Union[str, TelephonyProvider]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TelephonyBindingListItem]: ...

        @distributed_trace
        def list_call_jobs(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                campaign_name: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                status: Optional[Union[str, TelephonyCallJobStatus]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TelephonyCallJob]: ...

        @distributed_trace
        def list_calls(
                self, 
                agent_name: str, 
                *, 
                before: Optional[str] = ..., 
                limit: Optional[int] = ..., 
                order: Optional[Union[str, PageOrder]] = ..., 
                provider: Optional[Union[str, TelephonyProvider]] = ..., 
                started_after_time: Optional[datetime] = ..., 
                started_before_time: Optional[datetime] = ..., 
                status: Optional[Union[str, TelephonyCallStatus]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TelephonyCallSummary]: ...

        @overload
        def replace_transfer_targets(
                self, 
                agent_name: str, 
                *, 
                content_type: str = "application/json", 
                etag: str, 
                match_condition: MatchConditions, 
                transfer_targets: List[TelephonyTransferTarget], 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @overload
        def replace_transfer_targets(
                self, 
                agent_name: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @overload
        def replace_transfer_targets(
                self, 
                agent_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyTransferTargets: ...

        @overload
        def transfer_call(
                self, 
                agent_name: str, 
                call_id: str, 
                *, 
                content_type: str = "application/json", 
                target: str, 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @overload
        def transfer_call(
                self, 
                agent_name: str, 
                call_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @overload
        def transfer_call(
                self, 
                agent_name: str, 
                call_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> TelephonyCallRecord: ...

        @overload
        def update_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                body: UpdateTelephonyBindingRequest, 
                *, 
                content_type: str = "application/merge-patch+json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        def update_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                body: JSON, 
                *, 
                content_type: str = "application/merge-patch+json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyBinding: ...

        @overload
        def update_binding(
                self, 
                agent_name: str, 
                binding_id: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                etag: str, 
                match_condition: MatchConditions, 
                **kwargs: Any
            ) -> TelephonyBinding: ...


namespace azure.ai.projects.telemetry

    def azure.ai.projects.telemetry.trace_function(span_name: Optional[str] = None) -> Callable: ...


    class azure.ai.projects.telemetry.AIProjectInstrumentor:

        def __init__(self) -> None: ...

        def instrument(
                self, 
                enable_content_recording: Optional[bool] = None, 
                enable_trace_context_propagation: Optional[bool] = None, 
                enable_baggage_propagation: Optional[bool] = None
            ) -> None: ...

        def is_content_recording_enabled(self) -> bool: ...

        def is_instrumented(self) -> bool: ...

        def uninstrument(self) -> None: ...


```