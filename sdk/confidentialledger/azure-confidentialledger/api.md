```py
namespace azure.confidentialledger

    class azure.confidentialledger.ConfidentialLedgerClient(_ConfidentialLedgerClientOperationsMixin): implements ContextManager 

        def __init__(
                self, 
                ledger_endpoint: str, 
                *, 
                api_version: str = ..., 
                **kwargs: Any
            ) -> None: ...

        def close(self) -> None: ...

        @overload
        def create_ledger_entry(
                self, 
                entry: LedgerEntry, 
                *, 
                collection_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                tags: Optional[str] = ..., 
                wait_for_commit: Optional[bool] = ..., 
                **kwargs: Any
            ) -> LedgerWriteResult: ...

        @overload
        def create_ledger_entry(
                self, 
                entry: LedgerEntry, 
                *, 
                collection_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                tags: Optional[str] = ..., 
                wait_for_commit: Optional[bool] = ..., 
                **kwargs: Any
            ) -> LedgerWriteResult: ...

        @overload
        def create_ledger_entry(
                self, 
                entry: IO[bytes], 
                *, 
                collection_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                tags: Optional[str] = ..., 
                wait_for_commit: Optional[bool] = ..., 
                **kwargs: Any
            ) -> LedgerWriteResult: ...

        @overload
        def create_or_update_ledger_user(
                self, 
                user_id: str, 
                user_multiple_roles: LedgerUserMultipleRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @overload
        def create_or_update_ledger_user(
                self, 
                user_id: str, 
                user_multiple_roles: LedgerUserMultipleRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @overload
        def create_or_update_ledger_user(
                self, 
                user_id: str, 
                user_multiple_roles: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @overload
        def create_or_update_user(
                self, 
                user_id: str, 
                user_details: LedgerUser, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUser: ...

        @overload
        def create_or_update_user(
                self, 
                user_id: str, 
                user_details: LedgerUser, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUser: ...

        @overload
        def create_or_update_user(
                self, 
                user_id: str, 
                user_details: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUser: ...

        @overload
        def create_user_defined_endpoint(
                self, 
                bundle: Bundle, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> None: ...

        @overload
        def create_user_defined_endpoint(
                self, 
                bundle: Bundle, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> None: ...

        @overload
        def create_user_defined_endpoint(
                self, 
                bundle: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> None: ...

        @overload
        def create_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function: UserDefinedFunction, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @overload
        def create_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function: UserDefinedFunction, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @overload
        def create_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @overload
        def create_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        def create_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        def create_user_defined_role_stable(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @distributed_trace
        def delete_ledger_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_user_defined_function(
                self, 
                function_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-02-23', params_added_on={'2026-02-23': ['api_version', 'role_name']}, api_versions_list=['2026-02-23', '2026-07-31-preview', '2027-02-01-preview'])
        def delete_user_defined_role_stable(
                self, 
                *, 
                role_name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        def execute_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function_execution_properties: Optional[UserDefinedFunctionExecutionProperties] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunctionExecutionResponse: ...

        @overload
        def execute_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function_execution_properties: Optional[UserDefinedFunctionExecutionProperties] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunctionExecutionResponse: ...

        @overload
        def execute_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function_execution_properties: Optional[IO[bytes]] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunctionExecutionResponse: ...

        @distributed_trace
        def get_constitution(self, **kwargs: Any) -> Constitution: ...

        @distributed_trace
        def get_current_ledger_entry(
                self, 
                *, 
                collection_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LedgerEntry: ...

        @distributed_trace
        def get_enclave_quotes(self, **kwargs: Any) -> ConfidentialLedgerEnclaves: ...

        @distributed_trace
        def get_ledger_entry(
                self, 
                transaction_id: str, 
                *, 
                collection_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LedgerQueryResult: ...

        @distributed_trace
        def get_ledger_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @distributed_trace
        def get_receipt(
                self, 
                transaction_id: str, 
                **kwargs: Any
            ) -> TransactionReceipt: ...

        @distributed_trace
        def get_runtime_options(self, **kwargs: Any) -> JsRuntimeOptions: ...

        @distributed_trace
        def get_transaction_status(
                self, 
                transaction_id: str, 
                **kwargs: Any
            ) -> TransactionStatus: ...

        @distributed_trace
        def get_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> LedgerUser: ...

        @distributed_trace
        def get_user_defined_endpoint(self, **kwargs: Any) -> Bundle: ...

        @distributed_trace
        def get_user_defined_endpoints_module(
                self, 
                *, 
                module_name: str, 
                **kwargs: Any
            ) -> ModuleDef: ...

        @distributed_trace
        def get_user_defined_function(
                self, 
                function_id: str, 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @distributed_trace
        def get_user_defined_role(
                self, 
                *, 
                role_name: str, 
                **kwargs: Any
            ) -> UserDefinedRole: ...

        @distributed_trace
        def list_collections(self, **kwargs: Any) -> ItemPaged[Collection]: ...

        @distributed_trace
        def list_consortium_members(self, **kwargs: Any) -> ItemPaged[ConsortiumMember]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2027-02-01-preview': ['include_pending']}, api_versions_list=['2024-12-09-preview', '2026-02-23', '2026-07-31-preview', '2027-02-01-preview'])
        def list_ledger_entries(
                self, 
                *, 
                collection_id: Optional[str] = ..., 
                from_transaction_id: Optional[str] = ..., 
                include_pending: Optional[bool] = ..., 
                tag: Optional[str] = ..., 
                to_transaction_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[LedgerEntry]: ...

        @distributed_trace
        def list_ledger_users(self, **kwargs: Any) -> ItemPaged[LedgerUserMultipleRoles]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-02-23', params_added_on={'2026-02-23': ['api_version', 'collection_id', 'accept']}, api_versions_list=['2026-02-23', '2026-07-31-preview', '2027-02-01-preview'])
        def list_tags(
                self, 
                *, 
                collection_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> ItemPaged[str]: ...

        @distributed_trace
        def list_user_defined_functions(self, **kwargs: Any) -> ItemPaged[UserDefinedFunction]: ...

        @distributed_trace
        def list_users(self, **kwargs: Any) -> ItemPaged[LedgerUser]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...

        @overload
        def update_runtime_options_stable(
                self, 
                js_runtime_options: JsRuntimeOptions, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> JsRuntimeOptions: ...

        @overload
        def update_runtime_options_stable(
                self, 
                js_runtime_options: JsRuntimeOptions, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> JsRuntimeOptions: ...

        @overload
        def update_runtime_options_stable(
                self, 
                js_runtime_options: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> JsRuntimeOptions: ...

        @overload
        def update_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        def update_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        def update_user_defined_role_stable(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...


namespace azure.confidentialledger.aio

    class azure.confidentialledger.aio.ConfidentialLedgerClient(_ConfidentialLedgerClientOperationsMixin): implements AsyncContextManager 

        def __init__(
                self, 
                ledger_endpoint: str, 
                *, 
                api_version: str = ..., 
                **kwargs: Any
            ) -> None: ...

        async def close(self) -> None: ...

        @overload
        async def create_ledger_entry(
                self, 
                entry: LedgerEntry, 
                *, 
                collection_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                tags: Optional[str] = ..., 
                wait_for_commit: Optional[bool] = ..., 
                **kwargs: Any
            ) -> LedgerWriteResult: ...

        @overload
        async def create_ledger_entry(
                self, 
                entry: LedgerEntry, 
                *, 
                collection_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                tags: Optional[str] = ..., 
                wait_for_commit: Optional[bool] = ..., 
                **kwargs: Any
            ) -> LedgerWriteResult: ...

        @overload
        async def create_ledger_entry(
                self, 
                entry: IO[bytes], 
                *, 
                collection_id: Optional[str] = ..., 
                content_type: str = "application/json", 
                tags: Optional[str] = ..., 
                wait_for_commit: Optional[bool] = ..., 
                **kwargs: Any
            ) -> LedgerWriteResult: ...

        @overload
        async def create_or_update_ledger_user(
                self, 
                user_id: str, 
                user_multiple_roles: LedgerUserMultipleRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @overload
        async def create_or_update_ledger_user(
                self, 
                user_id: str, 
                user_multiple_roles: LedgerUserMultipleRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @overload
        async def create_or_update_ledger_user(
                self, 
                user_id: str, 
                user_multiple_roles: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @overload
        async def create_or_update_user(
                self, 
                user_id: str, 
                user_details: LedgerUser, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUser: ...

        @overload
        async def create_or_update_user(
                self, 
                user_id: str, 
                user_details: LedgerUser, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUser: ...

        @overload
        async def create_or_update_user(
                self, 
                user_id: str, 
                user_details: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> LedgerUser: ...

        @overload
        async def create_user_defined_endpoint(
                self, 
                bundle: Bundle, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def create_user_defined_endpoint(
                self, 
                bundle: Bundle, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def create_user_defined_endpoint(
                self, 
                bundle: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def create_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function: UserDefinedFunction, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @overload
        async def create_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function: UserDefinedFunction, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @overload
        async def create_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @overload
        async def create_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        async def create_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        async def create_user_defined_role_stable(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @distributed_trace_async
        async def delete_ledger_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_user_defined_function(
                self, 
                function_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-02-23', params_added_on={'2026-02-23': ['api_version', 'role_name']}, api_versions_list=['2026-02-23', '2026-07-31-preview', '2027-02-01-preview'])
        async def delete_user_defined_role_stable(
                self, 
                *, 
                role_name: str, 
                **kwargs: Any
            ) -> None: ...

        @overload
        async def execute_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function_execution_properties: Optional[UserDefinedFunctionExecutionProperties] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunctionExecutionResponse: ...

        @overload
        async def execute_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function_execution_properties: Optional[UserDefinedFunctionExecutionProperties] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunctionExecutionResponse: ...

        @overload
        async def execute_user_defined_function(
                self, 
                function_id: str, 
                user_defined_function_execution_properties: Optional[IO[bytes]] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UserDefinedFunctionExecutionResponse: ...

        @distributed_trace_async
        async def get_constitution(self, **kwargs: Any) -> Constitution: ...

        @distributed_trace_async
        async def get_current_ledger_entry(
                self, 
                *, 
                collection_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LedgerEntry: ...

        @distributed_trace_async
        async def get_enclave_quotes(self, **kwargs: Any) -> ConfidentialLedgerEnclaves: ...

        @distributed_trace_async
        async def get_ledger_entry(
                self, 
                transaction_id: str, 
                *, 
                collection_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> LedgerQueryResult: ...

        @distributed_trace_async
        async def get_ledger_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> LedgerUserMultipleRoles: ...

        @distributed_trace_async
        async def get_receipt(
                self, 
                transaction_id: str, 
                **kwargs: Any
            ) -> TransactionReceipt: ...

        @distributed_trace_async
        async def get_runtime_options(self, **kwargs: Any) -> JsRuntimeOptions: ...

        @distributed_trace_async
        async def get_transaction_status(
                self, 
                transaction_id: str, 
                **kwargs: Any
            ) -> TransactionStatus: ...

        @distributed_trace_async
        async def get_user(
                self, 
                user_id: str, 
                **kwargs: Any
            ) -> LedgerUser: ...

        @distributed_trace_async
        async def get_user_defined_endpoint(self, **kwargs: Any) -> Bundle: ...

        @distributed_trace_async
        async def get_user_defined_endpoints_module(
                self, 
                *, 
                module_name: str, 
                **kwargs: Any
            ) -> ModuleDef: ...

        @distributed_trace_async
        async def get_user_defined_function(
                self, 
                function_id: str, 
                **kwargs: Any
            ) -> UserDefinedFunction: ...

        @distributed_trace_async
        async def get_user_defined_role(
                self, 
                *, 
                role_name: str, 
                **kwargs: Any
            ) -> UserDefinedRole: ...

        @distributed_trace
        def list_collections(self, **kwargs: Any) -> AsyncItemPaged[Collection]: ...

        @distributed_trace
        def list_consortium_members(self, **kwargs: Any) -> AsyncItemPaged[ConsortiumMember]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2027-02-01-preview': ['include_pending']}, api_versions_list=['2024-12-09-preview', '2026-02-23', '2026-07-31-preview', '2027-02-01-preview'])
        def list_ledger_entries(
                self, 
                *, 
                collection_id: Optional[str] = ..., 
                from_transaction_id: Optional[str] = ..., 
                include_pending: Optional[bool] = ..., 
                tag: Optional[str] = ..., 
                to_transaction_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[LedgerEntry]: ...

        @distributed_trace
        def list_ledger_users(self, **kwargs: Any) -> AsyncItemPaged[LedgerUserMultipleRoles]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-02-23', params_added_on={'2026-02-23': ['api_version', 'collection_id', 'accept']}, api_versions_list=['2026-02-23', '2026-07-31-preview', '2027-02-01-preview'])
        def list_tags(
                self, 
                *, 
                collection_id: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[str]: ...

        @distributed_trace
        def list_user_defined_functions(self, **kwargs: Any) -> AsyncItemPaged[UserDefinedFunction]: ...

        @distributed_trace
        def list_users(self, **kwargs: Any) -> AsyncItemPaged[LedgerUser]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...

        @overload
        async def update_runtime_options_stable(
                self, 
                js_runtime_options: JsRuntimeOptions, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> JsRuntimeOptions: ...

        @overload
        async def update_runtime_options_stable(
                self, 
                js_runtime_options: JsRuntimeOptions, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> JsRuntimeOptions: ...

        @overload
        async def update_runtime_options_stable(
                self, 
                js_runtime_options: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> JsRuntimeOptions: ...

        @overload
        async def update_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        async def update_user_defined_role_stable(
                self, 
                body: UserDefinedRoles, 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...

        @overload
        async def update_user_defined_role_stable(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/merge-patch+json", 
                **kwargs: Any
            ) -> UserDefinedRoles: ...


namespace azure.confidentialledger.models

    class azure.confidentialledger.models.ApplicationClaim(_Model):
        digest: Optional[ClaimDigest]
        kind: Union[str, ApplicationClaimKind]
        ledger_entry: Optional[LedgerEntryClaim]

        @overload
        def __init__(
                self, 
                *, 
                digest: Optional[ClaimDigest] = ..., 
                kind: Union[str, ApplicationClaimKind], 
                ledger_entry: Optional[LedgerEntryClaim] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ApplicationClaimKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLAIM_DIGEST = "ClaimDigest"
        LEDGER_ENTRY = "LedgerEntry"


    class azure.confidentialledger.models.ApplicationClaimProtocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LEDGER_ENTRY_V1 = "LedgerEntryV1"


    class azure.confidentialledger.models.Bundle(_Model):
        metadata: Metadata
        modules: list[ModuleDef]

        @overload
        def __init__(
                self, 
                *, 
                metadata: Metadata, 
                modules: list[ModuleDef]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ClaimDigest(_Model):
        protocol: Union[str, ApplicationClaimProtocol]
        value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                protocol: Union[str, ApplicationClaimProtocol], 
                value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.Collection(_Model):
        collection_id: str

        @overload
        def __init__(
                self, 
                *, 
                collection_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ConfidentialLedgerEnclaves(_Model):
        current_node_id: str
        enclave_quotes: dict[str, EnclaveQuote]

        @overload
        def __init__(
                self, 
                *, 
                current_node_id: str, 
                enclave_quotes: dict[str, EnclaveQuote]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ConfidentialLedgerError(_Model):
        error: Optional[ConfidentialLedgerErrorBody]


    class azure.confidentialledger.models.ConfidentialLedgerErrorBody(_Model):
        code: Optional[str]
        message: Optional[str]


    class azure.confidentialledger.models.ConfidentialLedgerQueryState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LOADING = "Loading"
        READY = "Ready"


    class azure.confidentialledger.models.ConfidentialLedgerUserRoleName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADMINISTRATOR = "Administrator"
        CONTRIBUTOR = "Contributor"
        READER = "Reader"


    class azure.confidentialledger.models.ConsortiumMember(_Model):
        certificate: str
        id: str

        @overload
        def __init__(
                self, 
                *, 
                certificate: str, 
                id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.Constitution(_Model):
        digest: str
        script: str

        @overload
        def __init__(
                self, 
                *, 
                digest: str, 
                script: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.EnclaveQuote(_Model):
        mrenclave: Optional[str]
        node_id: str
        quote_version: str
        raw: str

        @overload
        def __init__(
                self, 
                *, 
                mrenclave: Optional[str] = ..., 
                node_id: str, 
                quote_version: str, 
                raw: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.EndpointProperties(_Model):
        authn_policies: list[dict[str, Any]]
        forwarding_required: Union[str, ForwardingRequired]
        interpreter_reuse: Optional[InterpreterReusePolicy]
        js_function: Optional[str]
        js_module: Optional[str]
        mode: Optional[Union[str, Mode]]
        openapi: Optional[dict[str, Any]]
        openapi_hidden: Optional[bool]
        redirection_strategy: Optional[Union[str, RedirectionStrategy]]

        @overload
        def __init__(
                self, 
                *, 
                authn_policies: list[dict[str, Any]], 
                forwarding_required: Union[str, ForwardingRequired], 
                interpreter_reuse: Optional[InterpreterReusePolicy] = ..., 
                js_function: Optional[str] = ..., 
                js_module: Optional[str] = ..., 
                mode: Optional[Union[str, Mode]] = ..., 
                openapi: Optional[dict[str, Any]] = ..., 
                openapi_hidden: Optional[bool] = ..., 
                redirection_strategy: Optional[Union[str, RedirectionStrategy]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ForwardingRequired(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALWAYS = "always"
        NEVER = "never"
        SOMETIMES = "sometimes"


    class azure.confidentialledger.models.InterpreterReusePolicy(_Model):
        key: str

        @overload
        def __init__(
                self, 
                *, 
                key: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.JsRuntimeOptions(_Model):
        log_exception_details: Optional[bool]
        max_cached_interpreters: Optional[int]
        max_execution_time_ms: Optional[int]
        max_heap_bytes: Optional[int]
        max_stack_bytes: Optional[int]
        return_exception_details: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                log_exception_details: Optional[bool] = ..., 
                max_cached_interpreters: Optional[int] = ..., 
                max_execution_time_ms: Optional[int] = ..., 
                max_heap_bytes: Optional[int] = ..., 
                max_stack_bytes: Optional[int] = ..., 
                return_exception_details: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.LedgerEntry(_Model):
        collection_id: Optional[str]
        contents: str
        post_hooks: Optional[list[UserDefinedFunctionHook]]
        pre_hooks: Optional[list[UserDefinedFunctionHook]]
        transaction_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                contents: str, 
                post_hooks: Optional[list[UserDefinedFunctionHook]] = ..., 
                pre_hooks: Optional[list[UserDefinedFunctionHook]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.LedgerEntryClaim(_Model):
        collection_id: Optional[str]
        contents: Optional[str]
        protocol: Union[str, ApplicationClaimProtocol]
        secret_key: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                collection_id: Optional[str] = ..., 
                contents: Optional[str] = ..., 
                protocol: Union[str, ApplicationClaimProtocol], 
                secret_key: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.LedgerQueryResult(_Model):
        entry: Optional[LedgerEntry]
        state: Union[str, ConfidentialLedgerQueryState]

        @overload
        def __init__(
                self, 
                *, 
                entry: Optional[LedgerEntry] = ..., 
                state: Union[str, ConfidentialLedgerQueryState]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.LedgerUser(_Model):
        assigned_role: Union[str, ConfidentialLedgerUserRoleName]
        user_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                assigned_role: Union[str, ConfidentialLedgerUserRoleName]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.LedgerUserMultipleRoles(_Model):
        assigned_roles: list[Union[str, ConfidentialLedgerUserRoleName]]
        user_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                assigned_roles: list[Union[str, ConfidentialLedgerUserRoleName]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.LedgerWriteResult(_Model):
        application_claims: Optional[list[ApplicationClaim]]
        collection_id: str
        receipt: Optional[ReceiptContents]
        state: Union[str, TransactionState]

        @overload
        def __init__(
                self, 
                *, 
                application_claims: Optional[list[ApplicationClaim]] = ..., 
                collection_id: str, 
                receipt: Optional[ReceiptContents] = ..., 
                state: Union[str, TransactionState]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.Metadata(_Model):
        endpoints: dict[str, MethodToEndpointProperties]

        @overload
        def __init__(
                self, 
                *, 
                endpoints: dict[str, MethodToEndpointProperties]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.MethodToEndpointProperties(_Model):
        delete: Optional[EndpointProperties]
        get_property: Optional[EndpointProperties]
        patch: Optional[EndpointProperties]
        put: Optional[EndpointProperties]

        @overload
        def __init__(
                self, 
                *, 
                delete: Optional[EndpointProperties] = ..., 
                get_property: Optional[EndpointProperties] = ..., 
                patch: Optional[EndpointProperties] = ..., 
                put: Optional[EndpointProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.Mode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HISTORICAL = "historical"
        READONLY = "readonly"
        READWRITE = "readwrite"


    class azure.confidentialledger.models.ModuleDef(_Model):
        module: str
        name: str

        @overload
        def __init__(
                self, 
                *, 
                module: str, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ReceiptContents(_Model):
        cert: Optional[str]
        leaf: Optional[str]
        leaf_components: Optional[ReceiptLeafComponents]
        node_id: str
        proof: list[ReceiptElement]
        root: Optional[str]
        service_endorsements: Optional[list[str]]
        signature: str

        @overload
        def __init__(
                self, 
                *, 
                cert: Optional[str] = ..., 
                leaf: Optional[str] = ..., 
                leaf_components: Optional[ReceiptLeafComponents] = ..., 
                node_id: str, 
                proof: list[ReceiptElement], 
                root: Optional[str] = ..., 
                service_endorsements: Optional[list[str]] = ..., 
                signature: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ReceiptElement(_Model):
        left: Optional[str]
        right: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                left: Optional[str] = ..., 
                right: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.ReceiptLeafComponents(_Model):
        claims_digest: Optional[str]
        commit_evidence: Optional[str]
        write_set_digest: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                claims_digest: Optional[str] = ..., 
                commit_evidence: Optional[str] = ..., 
                write_set_digest: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.RedirectionStrategy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NONE = "none"
        TO_BACKUP = "to_backup"
        TO_PRIMARY = "to_primary"


    class azure.confidentialledger.models.Role(_Model):
        role_actions: Optional[list[str]]
        role_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                role_actions: Optional[list[str]] = ..., 
                role_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.TransactionReceipt(_Model):
        application_claims: Optional[list[ApplicationClaim]]
        receipt: Optional[ReceiptContents]
        state: Union[str, ConfidentialLedgerQueryState]
        transaction_id: str

        @overload
        def __init__(
                self, 
                *, 
                application_claims: Optional[list[ApplicationClaim]] = ..., 
                receipt: Optional[ReceiptContents] = ..., 
                state: Union[str, ConfidentialLedgerQueryState], 
                transaction_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.TransactionState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMMITTED = "Committed"
        PENDING = "Pending"


    class azure.confidentialledger.models.TransactionStatus(_Model):
        state: Union[str, TransactionState]
        transaction_id: str

        @overload
        def __init__(
                self, 
                *, 
                state: Union[str, TransactionState], 
                transaction_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedFunction(_Model):
        code: str
        id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedFunctionExecutionError(_Model):
        message: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                message: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedFunctionExecutionProperties(_Model):
        arguments: Optional[list[str]]
        exported_function_name: Optional[str]
        runtime_options: Optional[JsRuntimeOptions]

        @overload
        def __init__(
                self, 
                *, 
                arguments: Optional[list[str]] = ..., 
                exported_function_name: Optional[str] = ..., 
                runtime_options: Optional[JsRuntimeOptions] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedFunctionExecutionResponse(_Model):
        error: Optional[UserDefinedFunctionExecutionError]
        result: Optional[UserDefinedFunctionExecutionResult]
        status: Union[str, UserDefinedFunctionExecutionStatus]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[UserDefinedFunctionExecutionError] = ..., 
                result: Optional[UserDefinedFunctionExecutionResult] = ..., 
                status: Union[str, UserDefinedFunctionExecutionStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedFunctionExecutionResult(_Model):
        return_value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                return_value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedFunctionExecutionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"


    class azure.confidentialledger.models.UserDefinedFunctionHook(_Model):
        function_id: str
        properties: Optional[UserDefinedFunctionExecutionProperties]

        @overload
        def __init__(
                self, 
                *, 
                function_id: str, 
                properties: Optional[UserDefinedFunctionExecutionProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedRole(_Model):
        role: list[Role]

        @overload
        def __init__(
                self, 
                *, 
                role: list[Role]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.confidentialledger.models.UserDefinedRoles(_Model):
        roles: list[Role]

        @overload
        def __init__(
                self, 
                *, 
                roles: list[Role]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.confidentialledger.types

    class azure.confidentialledger.types.Bundle(TypedDict, total=False):
        key "metadata": Required[Metadata]
        key "modules": Required[list[ModuleDef]]
        metadata: Metadata
        modules: list[ModuleDef]


    class azure.confidentialledger.types.EndpointProperties(TypedDict, total=False):
        key "authn_policies": Required[list[dict[str, Any]]]
        key "forwarding_required": Required[Union[str, ForwardingRequired]]
        key "interpreter_reuse": ForwardRef('InterpreterReusePolicy', module='types')
        key "js_function": str
        key "js_module": str
        key "mode": Union[str, Mode]
        key "openapi_hidden": bool
        key "redirection_strategy": Union[str, RedirectionStrategy]
        authn_policies: list[dict[str, Any]]
        forwarding_required: Union[str, ForwardingRequired]
        interpreter_reuse: InterpreterReusePolicy
        js_function: str
        js_module: str
        mode: Union[str, Mode]
        openapi: dict[str, Any]
        openapi_hidden: bool
        redirection_strategy: Union[str, RedirectionStrategy]


    class azure.confidentialledger.types.InterpreterReusePolicy(TypedDict, total=False):
        key "key": Required[str]
        key: str


    class azure.confidentialledger.types.JsRuntimeOptions(TypedDict, total=False):
        key "log_exception_details": bool
        key "max_cached_interpreters": int
        key "max_execution_time_ms": int
        key "max_heap_bytes": int
        key "max_stack_bytes": int
        key "return_exception_details": bool
        log_exception_details: bool
        max_cached_interpreters: int
        max_execution_time_ms: int
        max_heap_bytes: int
        max_stack_bytes: int
        return_exception_details: bool


    class azure.confidentialledger.types.LedgerEntry(TypedDict, total=False):
        key "collectionId": str
        key "contents": Required[str]
        key "transactionId": str
        collectionId: str
        contents: str
        postHooks: list[UserDefinedFunctionHook]
        preHooks: list[UserDefinedFunctionHook]
        transactionId: str


    class azure.confidentialledger.types.LedgerUser(TypedDict, total=False):
        key "assignedRole": Required[Union[str, ConfidentialLedgerUserRoleName]]
        key "userId": str
        assignedRole: Union[str, ConfidentialLedgerUserRoleName]
        userId: str


    class azure.confidentialledger.types.LedgerUserMultipleRoles(TypedDict, total=False):
        key "assignedRoles": Required[list[Union[str, ConfidentialLedgerUserRoleName]]]
        key "userId": str
        assignedRoles: list[Union[str, ConfidentialLedgerUserRoleName]]
        userId: str


    class azure.confidentialledger.types.Metadata(TypedDict, total=False):
        key "endpoints": Required[dict[str, MethodToEndpointProperties]]
        endpoints: dict[str, MethodToEndpointProperties]


    class azure.confidentialledger.types.MethodToEndpointProperties(TypedDict, total=False):
        key "delete": ForwardRef('EndpointProperties', module='types')
        key "get": ForwardRef('EndpointProperties', module='types')
        key "patch": ForwardRef('EndpointProperties', module='types')
        key "put": ForwardRef('EndpointProperties', module='types')
        delete: EndpointProperties
        get: EndpointProperties
        patch: EndpointProperties
        put: EndpointProperties


    class azure.confidentialledger.types.ModuleDef(TypedDict, total=False):
        key "module": Required[str]
        key "name": Required[str]
        module: str
        name: str


    class azure.confidentialledger.types.Role(TypedDict, total=False):
        key "roleName": str
        roleActions: list[str]
        roleName: str


    class azure.confidentialledger.types.UserDefinedFunction(TypedDict, total=False):
        key "code": Required[str]
        key "id": str
        code: str
        id: str


    class azure.confidentialledger.types.UserDefinedFunctionExecutionProperties(TypedDict, total=False):
        key "exportedFunctionName": str
        key "runtimeOptions": ForwardRef('JsRuntimeOptions', module='types')
        arguments: list[str]
        exportedFunctionName: str
        runtimeOptions: JsRuntimeOptions


    class azure.confidentialledger.types.UserDefinedFunctionHook(TypedDict, total=False):
        key "functionId": Required[str]
        key "properties": ForwardRef('UserDefinedFunctionExecutionProperties', module='types')
        functionId: str
        properties: UserDefinedFunctionExecutionProperties


    class azure.confidentialledger.types.UserDefinedRoles(TypedDict, total=False):
        key "roles": Required[list[Role]]
        roles: list[Role]


```