```py
namespace azure.playwrightworkspaces

    class azure.playwrightworkspaces.PlaywrightClient: implements ContextManager 
        access_tokens: AccessTokensOperations
        browser_profiles: BrowserProfilesOperations
        browser_sessions: BrowserSessionsOperations
        proxy_configs: ProxyConfigsOperations
        secret_stores: SecretStoresOperations
        test_runs: TestRunsOperations
        workspaces: WorkspacesOperations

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


namespace azure.playwrightworkspaces.aio

    class azure.playwrightworkspaces.aio.PlaywrightClient: implements AsyncContextManager 
        access_tokens: AccessTokensOperations
        browser_profiles: BrowserProfilesOperations
        browser_sessions: BrowserSessionsOperations
        proxy_configs: ProxyConfigsOperations
        secret_stores: SecretStoresOperations
        test_runs: TestRunsOperations
        workspaces: WorkspacesOperations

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


namespace azure.playwrightworkspaces.aio.operations

    class azure.playwrightworkspaces.aio.operations.AccessTokensOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_replace(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                resource: AccessToken, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @overload
        async def create_or_replace(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                resource: AccessToken, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @overload
        async def create_or_replace(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @distributed_trace_async
        async def delete(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @distributed_trace
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AccessToken]: ...


    class azure.playwrightworkspaces.aio.operations.BrowserProfilesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                browser_profile_id: str, 
                resource: BrowserProfile, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @overload
        async def create_or_update(
                self, 
                browser_profile_id: str, 
                resource: BrowserProfile, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @overload
        async def create_or_update(
                self, 
                browser_profile_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'browser_profile_id', 'client_request_id', 'x_ms_useragent']}, api_versions_list=['2026-12-01-preview'])
        async def delete(
                self, 
                browser_profile_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'browser_profile_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        async def get(
                self, 
                browser_profile_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        def list(
                self, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[BrowserProfile]: ...


    class azure.playwrightworkspaces.aio.operations.BrowserSessionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                workspace_id: str, 
                session_id: str, 
                resource: PatchRequestBrowserSession, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> PatchRequestBrowserSession: ...

        @overload
        async def create_or_update(
                self, 
                workspace_id: str, 
                session_id: str, 
                resource: PatchRequestBrowserSession, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> PatchRequestBrowserSession: ...

        @overload
        async def create_or_update(
                self, 
                workspace_id: str, 
                session_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> PatchRequestBrowserSession: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-04-01-preview', params_added_on={'2026-04-01-preview': ['api_version', 'workspace_id', 'session_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        async def get(
                self, 
                workspace_id: str, 
                session_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserSession: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01-preview', params_added_on={'2026-04-01-preview': ['api_version', 'workspace_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[BrowserSession]: ...


    class azure.playwrightworkspaces.aio.operations.ProxyConfigsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_replace(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        async def create_or_replace(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        async def create_or_replace(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'workspace_id', 'proxy_config_id', 'client_request_id', 'x_ms_useragent']}, api_versions_list=['2026-11-01-preview', '2026-12-01-preview'])
        async def delete(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'workspace_id', 'proxy_config_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-11-01-preview', '2026-12-01-preview'])
        async def get(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'workspace_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-11-01-preview', '2026-12-01-preview'])
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[ProxyConfig]: ...

        @overload
        async def update(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        async def update(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        async def update(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...


    class azure.playwrightworkspaces.aio.operations.SecretStoresOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                secret_store_id: str, 
                resource: SecretStore, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @overload
        async def create_or_update(
                self, 
                secret_store_id: str, 
                resource: SecretStore, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @overload
        async def create_or_update(
                self, 
                secret_store_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'secret_store_id', 'client_request_id', 'x_ms_useragent']}, api_versions_list=['2026-12-01-preview'])
        async def delete(
                self, 
                secret_store_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'secret_store_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        async def get(
                self, 
                secret_store_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        def list(
                self, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SecretStore]: ...


    class azure.playwrightworkspaces.aio.operations.TestRunsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                workspace_id: str, 
                run_id: str, 
                resource: TestRun, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @overload
        async def create_or_update(
                self, 
                workspace_id: str, 
                run_id: str, 
                resource: TestRun, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @overload
        async def create_or_update(
                self, 
                workspace_id: str, 
                run_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-04-01-preview', params_added_on={'2026-04-01-preview': ['api_version', 'workspace_id', 'run_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        async def get(
                self, 
                workspace_id: str, 
                run_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @distributed_trace
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[TestRun]: ...


    class azure.playwrightworkspaces.aio.operations.WorkspacesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-01-01-preview', params_added_on={'2026-01-01-preview': ['api_version', 'workspace_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-01-01-preview', '2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        async def get(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> Workspace: ...

        @distributed_trace_async
        async def get_browsers(
                self, 
                workspace_id: str, 
                *, 
                os: Union[str, _models.OS], 
                run_id: Optional[str] = ..., 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...


namespace azure.playwrightworkspaces.models

    class azure.playwrightworkspaces.models.AccessToken(_Model):
        created_at: datetime
        expiry_at: datetime
        id: str
        jwt_token: Optional[str]
        name: str
        state: Union[str, AccessTokenState]

        @overload
        def __init__(
                self, 
                *, 
                expiry_at: datetime, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.AccessTokenState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "Active"
        EXPIRED = "Expired"


    class azure.playwrightworkspaces.models.BrowserProfile(_Model):
        archive_sha256: Optional[str]
        archive_uri: Optional[str]
        browser_type: Optional[Union[str, BrowserType]]
        description: Optional[str]
        id: str
        last_saved_at: Optional[datetime]
        last_saved_session_id: Optional[str]
        name: str
        operating_system: Optional[Union[str, _models.OS]]
        system_data: SystemData

        @overload
        def __init__(
                self, 
                *, 
                browser_type: Optional[Union[str, BrowserType]] = ..., 
                description: Optional[str] = ..., 
                name: str, 
                operating_system: Optional[Union[str, _models.OS]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.BrowserProfileBrowserSessionConfiguration(_Model):
        id: Optional[str]
        save_changes: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ..., 
                save_changes: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.BrowserSession(_Model):
        browser_endpoint: Optional[str]
        browser_profile: Optional[BrowserProfileBrowserSessionConfiguration]
        browser_region: Optional[str]
        browser_type: Union[str, BrowserType]
        creator_id: str
        creator_name: str
        display_name: str
        duration_in_milliseconds: Optional[int]
        end_time: Optional[datetime]
        id: str
        live_view_uri: Optional[str]
        operating_system: Union[str, _models.OS]
        protocol: Union[str, BrowserSessionProtocol]
        proxy_config: Optional[ProxyConfigReference]
        secret_store_id: Optional[str]
        session_artifacts: Optional[BrowserSessionArtifacts]
        source: BrowserSessionSource
        start_time: Optional[datetime]
        status: Union[str, BrowserSessionStatus]

        @overload
        def __init__(
                self, 
                *, 
                browser_profile: Optional[BrowserProfileBrowserSessionConfiguration] = ..., 
                browser_type: Union[str, BrowserType], 
                display_name: str, 
                operating_system: Union[str, _models.OS], 
                protocol: Union[str, BrowserSessionProtocol], 
                proxy_config: Optional[ProxyConfigReference] = ..., 
                secret_store_id: Optional[str] = ..., 
                session_artifacts: Optional[BrowserSessionArtifacts] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.BrowserSessionArtifact(_Model):
        type: Union[str, BrowserSessionArtifactType]
        uri: str


    class azure.playwrightworkspaces.models.BrowserSessionArtifactType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        TRACE = "Trace"


    class azure.playwrightworkspaces.models.BrowserSessionArtifacts(_Model):
        artifacts: Optional[list[BrowserSessionArtifact]]
        enabled: Union[str, EnablementStatus]
        error: Optional[ODataV4Format]
        status: Optional[Union[str, BrowserSessionArtifactsStatus]]
        web_uri: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Union[str, EnablementStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.BrowserSessionArtifactsStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        FAILED = "Failed"
        IN_PROGRESS = "InProgress"
        NOT_STARTED = "NotStarted"


    class azure.playwrightworkspaces.models.BrowserSessionProtocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CDP = "CDP"
        PLAYWRIGHT = "Playwright"


    class azure.playwrightworkspaces.models.BrowserSessionSource(_Model):
        id: str
        type: Union[str, BrowserSessionSourceType]


    class azure.playwrightworkspaces.models.BrowserSessionSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BROWSER_AUTOMATION_TOOL = "BrowserAutomationTool"
        MCP = "Mcp"
        OTHERS = "Others"
        PLAYWRIGHT_WORKSPACES_TEST_RUN = "PlaywrightWorkspacesTestRun"


    class azure.playwrightworkspaces.models.BrowserSessionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "Active"
        COMPLETED = "Completed"
        CREATED = "Created"
        FAILED = "Failed"


    class azure.playwrightworkspaces.models.BrowserType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHROMIUM = "Chromium"
        FIREFOX = "Firefox"
        WEBKIT = "Webkit"


    class azure.playwrightworkspaces.models.CiConfig(_Model):
        author: Optional[str]
        branch: Optional[str]
        commit_id: Optional[str]
        provider_name: Optional[str]
        revision_url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                author: Optional[str] = ..., 
                branch: Optional[str] = ..., 
                commit_id: Optional[str] = ..., 
                provider_name: Optional[str] = ..., 
                revision_url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.Credentials(_Model):
        password_secret_uri: str
        username_secret_uri: str

        @overload
        def __init__(
                self, 
                *, 
                password_secret_uri: str, 
                username_secret_uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.EnablementStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENABLED = "Enabled"


    class azure.playwrightworkspaces.models.IdentityType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SYSTEM_ASSIGNED = "SystemAssigned"
        USER_ASSIGNED = "UserAssigned"


    class azure.playwrightworkspaces.models.ManagedIdentity(_Model):
        resource_id: Optional[str]
        type: Optional[Union[str, IdentityType]]

        @overload
        def __init__(
                self, 
                *, 
                resource_id: Optional[str] = ..., 
                type: Optional[Union[str, IdentityType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.MicrosoftSigningKeyStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        IN_REVIEW = "InReview"
        REJECTED = "Rejected"


    class azure.playwrightworkspaces.models.OS(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LINUX = "Linux"
        WINDOWS = "Windows"


    class azure.playwrightworkspaces.models.PatchRequestBrowserSession(_Model):
        browser_endpoint: Optional[str]
        browser_profile: Optional[BrowserProfileBrowserSessionConfiguration]
        browser_region: Optional[str]
        browser_type: Optional[Union[str, BrowserType]]
        creator_id: Optional[str]
        creator_name: Optional[str]
        display_name: Optional[str]
        duration_in_milliseconds: Optional[int]
        end_time: Optional[datetime]
        id: str
        live_view_uri: Optional[str]
        operating_system: Optional[Union[str, _models.OS]]
        protocol: Union[str, BrowserSessionProtocol]
        proxy_config: Optional[ProxyConfigReference]
        secret_store_id: Optional[str]
        session_artifacts: Optional[BrowserSessionArtifacts]
        source: Optional[BrowserSessionSource]
        start_time: Optional[datetime]
        status: Optional[Union[str, BrowserSessionStatus]]

        @overload
        def __init__(
                self, 
                *, 
                browser_profile: Optional[BrowserProfileBrowserSessionConfiguration] = ..., 
                browser_type: Optional[Union[str, BrowserType]] = ..., 
                display_name: Optional[str] = ..., 
                operating_system: Optional[Union[str, _models.OS]] = ..., 
                protocol: Union[str, BrowserSessionProtocol], 
                proxy_config: Optional[ProxyConfigReference] = ..., 
                secret_store_id: Optional[str] = ..., 
                session_artifacts: Optional[BrowserSessionArtifacts] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.ProxyConfig(_Model):
        bypass: Optional[list[str]]
        description: Optional[str]
        id: str
        key_vault_reference_identity: Optional[ManagedIdentity]
        name: str
        proxy_pool: dict[str, ProxyEndpoint]
        system_data: SystemData

        @overload
        def __init__(
                self, 
                *, 
                bypass: Optional[list[str]] = ..., 
                description: Optional[str] = ..., 
                key_vault_reference_identity: Optional[ManagedIdentity] = ..., 
                name: str, 
                proxy_pool: dict[str, ProxyEndpoint]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.ProxyConfigReference(_Model):
        id: str
        name: str

        @overload
        def __init__(
                self, 
                *, 
                id: str, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.ProxyEndpoint(_Model):
        credentials: Optional[Credentials]
        pattern: Optional[list[str]]
        priority: Optional[int]
        server: str

        @overload
        def __init__(
                self, 
                *, 
                credentials: Optional[Credentials] = ..., 
                pattern: Optional[list[str]] = ..., 
                priority: Optional[int] = ..., 
                server: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.RunConfig(_Model):
        framework: Optional[RunFramework]
        max_workers: Optional[int]
        sdk_language: Optional[Union[str, SDKLanguage]]

        @overload
        def __init__(
                self, 
                *, 
                framework: Optional[RunFramework] = ..., 
                max_workers: Optional[int] = ..., 
                sdk_language: Optional[Union[str, SDKLanguage]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.RunFramework(_Model):
        name: Optional[str]
        runner_name: Optional[str]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                runner_name: Optional[str] = ..., 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.RunStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLIENT_COMPLETE = "CLIENT_COMPLETE"
        RUNNING = "RUNNING"
        SERVER_COMPLETE = "SERVER_COMPLETE"


    class azure.playwrightworkspaces.models.RunSummary(_Model):
        billable_time: Optional[int]
        duration: Optional[int]
        end_time: Optional[datetime]
        error_messages: Optional[list[str]]
        max_concurrent_browser_sessions: Optional[int]
        num_browser_sessions: Optional[int]
        start_time: datetime
        status: Union[str, RunStatus]


    class azure.playwrightworkspaces.models.SDKLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CSHARP = "CSHARP"
        JAVASCRIPT = "JAVASCRIPT"
        TYPESCRIPT = "TYPESCRIPT"


    class azure.playwrightworkspaces.models.SecretConfiguration(_Model):
        secrets: dict[str, str]

        @overload
        def __init__(
                self, 
                *, 
                secrets: dict[str, str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.SecretStore(_Model):
        description: Optional[str]
        domain_secrets: dict[str, SecretConfiguration]
        id: str
        key_vault_reference_identity: ManagedIdentity
        name: str
        system_data: SystemData

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                domain_secrets: dict[str, SecretConfiguration], 
                key_vault_reference_identity: ManagedIdentity, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.SubscriptionState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DELETED = "Deleted"
        REGISTERED = "Registered"
        SUSPENDED = "Suspended"
        UNREGISTERED = "Unregistered"
        WARNED = "Warned"


    class azure.playwrightworkspaces.models.SystemData(_Model):
        created_at: datetime
        created_by: str
        created_by_name: Optional[str]
        last_modified_at: datetime
        last_modified_by: str
        last_modified_by_name: Optional[str]


    class azure.playwrightworkspaces.models.TestRun(_Model):
        ci_config: Optional[CiConfig]
        config: Optional[RunConfig]
        creator_id: str
        creator_name: Optional[str]
        display_name: str
        id: str
        summary: RunSummary

        @overload
        def __init__(
                self, 
                *, 
                ci_config: Optional[CiConfig] = ..., 
                config: Optional[RunConfig] = ..., 
                display_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.playwrightworkspaces.models.Workspace(_Model):
        browser_profile: Optional[Union[str, EnablementStatus]]
        browser_proxy: Optional[Union[str, EnablementStatus]]
        id: str
        local_auth: Optional[Union[str, EnablementStatus]]
        location: str
        microsoft_signing_key_status: Optional[Union[str, MicrosoftSigningKeyStatus]]
        name: str
        regional_affinity: Optional[Union[str, EnablementStatus]]
        resource_id: str
        session_artifacts: Optional[Union[str, EnablementStatus]]
        state: Union[str, WorkspaceState]
        storage_identity: Optional[ManagedIdentity]
        storage_uri: Optional[str]
        subscription_id: str
        subscription_state: Union[str, SubscriptionState]
        tenant_id: str


    class azure.playwrightworkspaces.models.WorkspaceState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "Active"
        INACTIVE = "Inactive"


namespace azure.playwrightworkspaces.operations

    class azure.playwrightworkspaces.operations.AccessTokensOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_replace(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                resource: AccessToken, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @overload
        def create_or_replace(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                resource: AccessToken, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @overload
        def create_or_replace(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @distributed_trace
        def delete(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                workspace_id: str, 
                access_token_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> AccessToken: ...

        @distributed_trace
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AccessToken]: ...


    class azure.playwrightworkspaces.operations.BrowserProfilesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                browser_profile_id: str, 
                resource: BrowserProfile, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @overload
        def create_or_update(
                self, 
                browser_profile_id: str, 
                resource: BrowserProfile, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @overload
        def create_or_update(
                self, 
                browser_profile_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'browser_profile_id', 'client_request_id', 'x_ms_useragent']}, api_versions_list=['2026-12-01-preview'])
        def delete(
                self, 
                browser_profile_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'browser_profile_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        def get(
                self, 
                browser_profile_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserProfile: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        def list(
                self, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[BrowserProfile]: ...


    class azure.playwrightworkspaces.operations.BrowserSessionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                workspace_id: str, 
                session_id: str, 
                resource: PatchRequestBrowserSession, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> PatchRequestBrowserSession: ...

        @overload
        def create_or_update(
                self, 
                workspace_id: str, 
                session_id: str, 
                resource: PatchRequestBrowserSession, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> PatchRequestBrowserSession: ...

        @overload
        def create_or_update(
                self, 
                workspace_id: str, 
                session_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> PatchRequestBrowserSession: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01-preview', params_added_on={'2026-04-01-preview': ['api_version', 'workspace_id', 'session_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        def get(
                self, 
                workspace_id: str, 
                session_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> BrowserSession: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01-preview', params_added_on={'2026-04-01-preview': ['api_version', 'workspace_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[BrowserSession]: ...


    class azure.playwrightworkspaces.operations.ProxyConfigsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_replace(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        def create_or_replace(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        def create_or_replace(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'workspace_id', 'proxy_config_id', 'client_request_id', 'x_ms_useragent']}, api_versions_list=['2026-11-01-preview', '2026-12-01-preview'])
        def delete(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'workspace_id', 'proxy_config_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-11-01-preview', '2026-12-01-preview'])
        def get(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'workspace_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-11-01-preview', '2026-12-01-preview'])
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[ProxyConfig]: ...

        @overload
        def update(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        def update(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: ProxyConfig, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...

        @overload
        def update(
                self, 
                workspace_id: str, 
                proxy_config_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ProxyConfig: ...


    class azure.playwrightworkspaces.operations.SecretStoresOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                secret_store_id: str, 
                resource: SecretStore, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @overload
        def create_or_update(
                self, 
                secret_store_id: str, 
                resource: SecretStore, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @overload
        def create_or_update(
                self, 
                secret_store_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'secret_store_id', 'client_request_id', 'x_ms_useragent']}, api_versions_list=['2026-12-01-preview'])
        def delete(
                self, 
                secret_store_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'secret_store_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        def get(
                self, 
                secret_store_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> SecretStore: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-12-01-preview', params_added_on={'2026-12-01-preview': ['api_version', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-12-01-preview'])
        def list(
                self, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SecretStore]: ...


    class azure.playwrightworkspaces.operations.TestRunsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                workspace_id: str, 
                run_id: str, 
                resource: TestRun, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @overload
        def create_or_update(
                self, 
                workspace_id: str, 
                run_id: str, 
                resource: TestRun, 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @overload
        def create_or_update(
                self, 
                workspace_id: str, 
                run_id: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01-preview', params_added_on={'2026-04-01-preview': ['api_version', 'workspace_id', 'run_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        def get(
                self, 
                workspace_id: str, 
                run_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> TestRun: ...

        @distributed_trace
        def list(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[TestRun]: ...


    class azure.playwrightworkspaces.operations.WorkspacesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-01-01-preview', params_added_on={'2026-01-01-preview': ['api_version', 'workspace_id', 'client_request_id', 'x_ms_useragent', 'accept']}, api_versions_list=['2026-01-01-preview', '2026-04-01-preview', '2026-06-01-preview', '2026-10-01-preview', '2026-11-01-preview', '2026-12-01-preview'])
        def get(
                self, 
                workspace_id: str, 
                *, 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> Workspace: ...

        @distributed_trace
        def get_browsers(
                self, 
                workspace_id: str, 
                *, 
                os: Union[str, _models.OS], 
                run_id: Optional[str] = ..., 
                x_ms_useragent: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...


namespace azure.playwrightworkspaces.types

    class azure.playwrightworkspaces.types.AccessToken(TypedDict, total=False):
        key "createdAt": Required[str]
        key "expiryAt": Required[str]
        key "id": Required[str]
        key "jwtToken": str
        key "name": Required[str]
        key "state": Required[Union[str, AccessTokenState]]
        createdAt: str
        expiryAt: str
        id: str
        jwtToken: str
        name: str
        state: Union[str, AccessTokenState]


    class azure.playwrightworkspaces.types.BrowserProfile(TypedDict, total=False):
        key "archiveSha256": str
        key "archiveUri": str
        key "browserType": Union[str, BrowserType]
        key "description": str
        key "id": Required[str]
        key "lastSavedAt": str
        key "lastSavedSessionId": str
        key "name": Required[str]
        key "operatingSystem": Union[str, OS]
        key "systemData": Required[SystemData]
        archiveSha256: str
        archiveUri: str
        browserType: Union[str, BrowserType]
        description: str
        id: str
        lastSavedAt: str
        lastSavedSessionId: str
        name: str
        operatingSystem: Union[str, OS]
        systemData: SystemData


    class azure.playwrightworkspaces.types.BrowserProfileBrowserSessionConfiguration(TypedDict, total=False):
        key "id": str
        key "saveChanges": bool
        id: str
        saveChanges: bool


    class azure.playwrightworkspaces.types.BrowserSessionArtifact(TypedDict, total=False):
        key "type": Required[Union[str, BrowserSessionArtifactType]]
        key "uri": Required[str]
        type: Union[str, BrowserSessionArtifactType]
        uri: str


    class azure.playwrightworkspaces.types.BrowserSessionArtifacts(TypedDict, total=False):
        key "enabled": Required[Union[str, EnablementStatus]]
        key "error": ODataV4Format
        key "status": Union[str, BrowserSessionArtifactsStatus]
        key "webUri": str
        artifacts: list[BrowserSessionArtifact]
        enabled: Union[str, EnablementStatus]
        error: ODataV4Format
        status: Union[str, BrowserSessionArtifactsStatus]
        webUri: str


    class azure.playwrightworkspaces.types.BrowserSessionSource(TypedDict, total=False):
        key "id": Required[str]
        key "type": Required[Union[str, BrowserSessionSourceType]]
        id: str
        type: Union[str, BrowserSessionSourceType]


    class azure.playwrightworkspaces.types.CiConfig(TypedDict, total=False):
        key "author": str
        key "branch": str
        key "commitId": str
        key "providerName": str
        key "revisionUrl": str
        author: str
        branch: str
        commitId: str
        providerName: str
        revisionUrl: str


    class azure.playwrightworkspaces.types.Credentials(TypedDict, total=False):
        key "passwordSecretUri": Required[str]
        key "usernameSecretUri": Required[str]
        passwordSecretUri: str
        usernameSecretUri: str


    class azure.playwrightworkspaces.types.ManagedIdentity(TypedDict, total=False):
        key "resourceId": str
        key "type": Union[str, IdentityType]
        resourceId: str
        type: Union[str, IdentityType]


    class azure.playwrightworkspaces.types.PatchRequestBrowserSession(TypedDict, total=False):
        key "browserEndpoint": str
        key "browserProfile": ForwardRef('BrowserProfileBrowserSessionConfiguration', module='types')
        key "browserRegion": str
        key "browserType": Union[str, BrowserType]
        key "creatorId": str
        key "creatorName": str
        key "displayName": str
        key "durationInMilliseconds": int
        key "endTime": str
        key "id": Required[str]
        key "liveViewUri": str
        key "operatingSystem": Union[str, OS]
        key "protocol": Required[Union[str, BrowserSessionProtocol]]
        key "proxyConfig": ForwardRef('ProxyConfigReference', module='types')
        key "secretStoreId": str
        key "sessionArtifacts": ForwardRef('BrowserSessionArtifacts', module='types')
        key "source": ForwardRef('BrowserSessionSource', module='types')
        key "startTime": str
        key "status": Union[str, BrowserSessionStatus]
        browserEndpoint: str
        browserProfile: BrowserProfileBrowserSessionConfiguration
        browserRegion: str
        browserType: Union[str, BrowserType]
        creatorId: str
        creatorName: str
        displayName: str
        durationInMilliseconds: int
        endTime: str
        id: str
        liveViewUri: str
        operatingSystem: Union[str, OS]
        protocol: Union[str, BrowserSessionProtocol]
        proxyConfig: ProxyConfigReference
        secretStoreId: str
        sessionArtifacts: BrowserSessionArtifacts
        source: BrowserSessionSource
        startTime: str
        status: Union[str, BrowserSessionStatus]


    class azure.playwrightworkspaces.types.ProxyConfig(TypedDict, total=False):
        key "description": str
        key "id": Required[str]
        key "keyVaultReferenceIdentity": ForwardRef('ManagedIdentity', module='types')
        key "name": Required[str]
        key "proxyPool": Required[dict[str, ProxyEndpoint]]
        key "systemData": Required[SystemData]
        bypass: list[str]
        description: str
        id: str
        keyVaultReferenceIdentity: ManagedIdentity
        name: str
        proxyPool: dict[str, ProxyEndpoint]
        systemData: SystemData


    class azure.playwrightworkspaces.types.ProxyConfigReference(TypedDict, total=False):
        key "id": Required[str]
        key "name": Required[str]
        id: str
        name: str


    class azure.playwrightworkspaces.types.ProxyEndpoint(TypedDict, total=False):
        key "credentials": ForwardRef('Credentials', module='types')
        key "priority": int
        key "server": Required[str]
        credentials: Credentials
        pattern: list[str]
        priority: int
        server: str


    class azure.playwrightworkspaces.types.RunConfig(TypedDict, total=False):
        key "framework": ForwardRef('RunFramework', module='types')
        key "maxWorkers": int
        key "sdkLanguage": Union[str, SDKLanguage]
        framework: RunFramework
        maxWorkers: int
        sdkLanguage: Union[str, SDKLanguage]


    class azure.playwrightworkspaces.types.RunFramework(TypedDict, total=False):
        key "name": str
        key "runnerName": str
        key "version": str
        name: str
        runnerName: str
        version: str


    class azure.playwrightworkspaces.types.RunSummary(TypedDict, total=False):
        key "billableTime": int
        key "duration": int
        key "endTime": str
        key "maxConcurrentBrowserSessions": int
        key "numBrowserSessions": int
        key "startTime": Required[str]
        key "status": Required[Union[str, RunStatus]]
        billableTime: int
        duration: int
        endTime: str
        errorMessages: list[str]
        maxConcurrentBrowserSessions: int
        numBrowserSessions: int
        startTime: str
        status: Union[str, RunStatus]


    class azure.playwrightworkspaces.types.SecretConfiguration(TypedDict, total=False):
        key "secrets": Required[dict[str, str]]
        secrets: dict[str, str]


    class azure.playwrightworkspaces.types.SecretStore(TypedDict, total=False):
        key "description": str
        key "domainSecrets": Required[dict[str, SecretConfiguration]]
        key "id": Required[str]
        key "keyVaultReferenceIdentity": Required[ManagedIdentity]
        key "name": Required[str]
        key "systemData": Required[SystemData]
        description: str
        domainSecrets: dict[str, SecretConfiguration]
        id: str
        keyVaultReferenceIdentity: ManagedIdentity
        name: str
        systemData: SystemData


    class azure.playwrightworkspaces.types.SystemData(TypedDict, total=False):
        key "createdAt": Required[str]
        key "createdBy": Required[str]
        key "createdByName": str
        key "lastModifiedAt": Required[str]
        key "lastModifiedBy": Required[str]
        key "lastModifiedByName": str
        createdAt: str
        createdBy: str
        createdByName: str
        lastModifiedAt: str
        lastModifiedBy: str
        lastModifiedByName: str


    class azure.playwrightworkspaces.types.TestRun(TypedDict, total=False):
        key "ciConfig": ForwardRef('CiConfig', module='types')
        key "config": ForwardRef('RunConfig', module='types')
        key "creatorId": Required[str]
        key "creatorName": str
        key "displayName": Required[str]
        key "id": Required[str]
        key "summary": Required[RunSummary]
        ciConfig: CiConfig
        config: RunConfig
        creatorId: str
        creatorName: str
        displayName: str
        id: str
        summary: RunSummary


```