```py
namespace azure.cosmos

    @dataclass(frozen=True, kw_only=True)
    class azure.cosmos.ConnectionPoolOptions:
        connection_timeout: Optional[float]
        data_http_request_timeout: Optional[float]
        idle_connection_timeout: Optional[float]
        max_idle_connections_per_endpoint: Optional[int]
        metadata_http_request_timeout: Optional[float]
        proxy_allowed: Optional[bool]

        def __delattr__() -> None: ...

        def __eq__() -> None: ...

        def __hash__() -> None: ...

        def __init__(
                self, 
                *, 
                connection_timeout: Optional[float] = ..., 
                data_http_request_timeout: Optional[float] = ..., 
                idle_connection_timeout: Optional[float] = ..., 
                max_idle_connections_per_endpoint: Optional[int] = ..., 
                metadata_http_request_timeout: Optional[float] = ..., 
                proxy_allowed: Optional[bool] = ...
            ) -> None: ...

        def __post_init__(self) -> None: ...

        def __repr__() -> None: ...

        def __setattr__() -> None: ...


    class azure.cosmos.ConnectionRetryPolicy(RetryPolicy):
        BACKOFF_MAX = 120

        def __init__(
                self, 
                *, 
                retry_backoff_factor: Optional[float] = ..., 
                retry_backoff_max: Optional[int] = ..., 
                retry_connect: Optional[int] = ..., 
                retry_mode: Optional[RetryMode] = ..., 
                retry_on_status_codes: Optional[Iterable[int]] = ..., 
                retry_read: Optional[int] = ..., 
                retry_status: Optional[int] = ..., 
                retry_total: Optional[int] = ..., 
                timeout: Optional[int] = ...
            ) -> None: ...

        def send(self, request: PipelineRequest) -> PipelineResponse: ...


    class azure.cosmos.ConsistencyLevel:
        BoundedStaleness: Literal["BoundedStaleness"] = BoundedStaleness
        ConsistentPrefix: Literal["ConsistentPrefix"] = ConsistentPrefix
        Eventual: Literal["Eventual"] = Eventual
        Session: Literal["Session"] = Session
        Strong: Literal["Strong"] = Strong


    class azure.cosmos.ContainerProxy:
        container_link: str
        id: str

        def __getattr__(self, name): ...

        def __init__(
                self, 
                client_connection: CosmosClientConnection, 
                database_link: str, 
                id: str, 
                properties: Optional[dict[str, Any]] = None
            ) -> None: ...

        def __repr__(self) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def begin_replace_throughput(
                self, 
                throughput: Optional[Union[int, ThroughputProperties]] = None, 
                *, 
                content_type: Optional[str] = ..., 
                continuation_token: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> ThroughputPoller: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def create_item(
                self, 
                body: Mapping[str, Any], 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                indexing_directive: Optional[int] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        @reject_item_conditions()
        def delete_all_items_by_partition_key(
                self, 
                partition_key: PartitionKeyType, 
                *, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        def delete_item(
                self, 
                item: Union[Mapping[str, Any], str], 
                partition_key: PartitionKeyType, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def execute_item_batch(
                self, 
                batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ]], Tuple[str, Tuple[Any, ], dict[str, Any]]]], 
                partition_key: PartitionKeyType, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosList: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def feed_range_from_partition_key(self, partition_key: PartitionKeyType) -> CosmosDict: ...

        def get_latest_session_token(
                self, 
                feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]], 
                target_feed_range: dict[str, Any]
            ) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def get_throughput(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Optional[ThroughputProperties]: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def is_feed_range_subset(
                self, 
                parent_feed_range: dict[str, Any], 
                child_feed_range: dict[str, Any]
            ) -> bool: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def patch_item(
                self, 
                item: Union[str, dict[str, Any]], 
                partition_key: PartitionKeyType, 
                patch_operations: list[dict[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                filter_predicate: Optional[str] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                patch_strategy: Optional[Literal[Auto, ServerSide, ClientSide]] = ..., 
                patch_tracking_id: Optional[Union[str, UUID]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @overload
        def query_items(
                self, 
                query: str, 
                parameters: Optional[list[dict[str, object]]] = None, 
                partition_key: Optional[PartitionKeyType] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: Optional[str] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_buffered_query_window: Optional[int] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                query_plan_mode: Optional[Literal[LocalPreferred, GatewayOnly]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: Optional[str] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                feed_range: dict[str, Any], 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_buffered_query_window: Optional[int] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                query_plan_mode: Optional[Literal[LocalPreferred, GatewayOnly]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key: PartitionKeyType, 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                feed_range: dict[str, Any], 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: str, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read(
                self, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                populate_partition_key_range_statistics: Optional[bool] = ..., 
                populate_quota_info: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def read_feed_ranges(
                self, 
                *, 
                force_refresh: bool = False, 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read_items(
                self, 
                items: Sequence[Tuple[str, PartitionKeyType]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[list[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosList: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def replace_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                body: Union[Mapping[str, Any], str, bytes, bytearray], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def semantic_rerank(
                self, 
                *, 
                context: str, 
                documents: list[str], 
                options: Optional[dict[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def upsert_item(
                self, 
                body: Mapping[str, Any], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...


    class azure.cosmos.CosmosClient: implements ContextManager 

        def __getattr__(self, name): ...

        @validate_client_keywords(is_async=False, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
        def __init__(
                self, 
                url: str, 
                credential: Union[TokenCredential, str, dict[str, Any]], 
                *, 
                _fault_injection_rules: Optional[Sequence[Mapping[str, Any]]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                connection_mode: Optional[Literal[Gateway, 0]] = ..., 
                connection_policy: Optional[ConnectionPolicy] = ..., 
                diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = ..., 
                enable_compact_utf8_item_writes: bool = False, 
                excluded_locations: Union[Sequence[str], None, Unset] = UNSET, 
                headers: Optional[Mapping[str, str]] = ..., 
                logger: Optional[Logger] = ..., 
                no_response_on_write: Optional[bool] = ..., 
                preferred_locations: Union[Sequence[str], None, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                retry_throttle_total: Optional[int] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                throttle_retry_wait_threshold_seconds: Optional[int] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                user_agent_suffix: Optional[str] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        @classmethod
        @validate_client_keywords(is_async=False, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
        def from_connection_string(
                cls, 
                conn_str: str, 
                *, 
                _fault_injection_rules: Optional[Sequence[Mapping[str, Any]]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                connection_mode: Optional[Literal[Gateway, 0]] = ..., 
                connection_policy: Optional[ConnectionPolicy] = ..., 
                diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = ..., 
                enable_compact_utf8_item_writes: bool = False, 
                excluded_locations: Union[Sequence[str], None, Unset] = UNSET, 
                headers: Optional[Mapping[str, str]] = ..., 
                logger: Optional[Logger] = ..., 
                no_response_on_write: Optional[bool] = ..., 
                preferred_locations: Union[Sequence[str], None, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                retry_throttle_total: Optional[int] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                throttle_retry_wait_threshold_seconds: Optional[int] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                user_agent_suffix: Optional[str] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosClient: ...

        def close(self) -> None: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> DatabaseProxy: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> DatabaseProxy: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        def delete_database(
                self, 
                database: Union[str, DatabaseProxy, Mapping[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        def get_database_client(self, database: Union[str, DatabaseProxy, Mapping[str, Any]]) -> DatabaseProxy: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def list_databases(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def query_databases(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...


    class azure.cosmos.CosmosDict(dict[str, Any], _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        property patch_tracking_id: Optional[str]    # Read-only

        def __init__(
                self, 
                original_dict: Optional[Mapping[str, Any]], 
                /, 
                *, 
                patch_tracking_id: Optional[str] = ..., 
                response_headers: CaseInsensitiveDict
            ) -> None: ...

        def get_response_headers(self) -> CaseInsensitiveDict: ...


    class azure.cosmos.CosmosList(list[dict[str, Any]], _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only

        def __init__(
                self, 
                original_list: Optional[Iterable[dict[str, Any]]], 
                /, 
                *, 
                response_headers: CaseInsensitiveDict
            ) -> None: ...

        def get_response_headers(self) -> CaseInsensitiveDict: ...


    @dataclass(frozen=True, init=False, eq=False)
    class azure.cosmos.CosmosRuntime:
        connection_pool: ConnectionPoolOptions

        def __delattr__() -> None: ...

        def __init__(self) -> None: ...

        def __repr__() -> None: ...

        def __setattr__() -> None: ...

        @classmethod
        def create(
                cls, 
                *, 
                connection_pool: Optional[ConnectionPoolOptions] = ...
            ) -> CosmosRuntime: ...

        @classmethod
        async def create_async(
                cls, 
                *, 
                connection_pool: Optional[ConnectionPoolOptions] = ...
            ) -> CosmosRuntime: ...


    class azure.cosmos.DataType:
        LineString: Literal["LineString"] = LineString
        MultiPolygon: Literal["MultiPolygon"] = MultiPolygon
        Number: Literal["Number"] = Number
        Point: Literal["Point"] = Point
        Polygon: Literal["Polygon"] = Polygon
        String: Literal["String"] = String


    class azure.cosmos.DatabaseProxy:
        id

        def __getattr__(self, name): ...

        def __init__(
                self, 
                client_connection: CosmosClientConnection, 
                id: str, 
                properties: Optional[dict[str, Any]] = None
            ) -> None: ...

        def __repr__(self) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def begin_replace_throughput(
                self, 
                throughput: Optional[Union[int, ThroughputProperties]] = None, 
                *, 
                content_type: Optional[str] = ..., 
                continuation_token: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> ThroughputPoller: ...

        @overload
        def create_container(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        def create_container(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @overload
        def create_container_if_not_exists(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        def create_container_if_not_exists(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        def delete_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        def get_container_client(self, container: Union[str, ContainerProxy, Mapping[str, Any]]) -> ContainerProxy: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def get_throughput(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Optional[ThroughputProperties]: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def list_containers(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def query_containers(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read(
                self, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                if_match: Optional[str] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                if_match: Optional[str] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...


    class azure.cosmos.GlobalSecondaryIndexDefinition:
        property definition: str    # Read-only
        property source_container_id: str    # Read-only
        property source_container_rid: Optional[str]    # Read-only
        property status: Optional[str]    # Read-only

        def __init__(
                self, 
                source_container_id: str, 
                definition: str
            ): ...


    class azure.cosmos.IndexKind:
        Hash: Literal["Hash"] = Hash
        MultiHash: Literal["MultiHash"] = MultiHash
        Range: Literal["Range"] = Range


    class azure.cosmos.IndexingMode:
        Consistent: Literal["consistent"] = consistent
        Lazy: Literal["lazy"] = lazy
        NoIndex: Literal["none"] = none


    class azure.cosmos.Offer(_DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        is_replace_pending: bool

        def __init__(
                self, 
                offer_throughput: Optional[int] = None, 
                properties: Optional[CosmosDict] = None, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ...
            ) -> None: ...

        def get_response_headers(self) -> Mapping[str, Any]: ...


    class azure.cosmos.PartitionKey(dict):
        property kind: Literal["MultiHash", "Hash"]
        property path: str
        property version: int
        kind: str
        path: str
        version: int

        @overload
        def __init__(
                self, 
                path: list[str], 
                *, 
                kind: Literal["MultiHash"] = "MultiHash", 
                version: int = _PartitionKeyVersion.V2
            ) -> None: ...

        @overload
        def __init__(
                self, 
                path: str, 
                *, 
                kind: Literal["Hash"] = "Hash", 
                version: int = _PartitionKeyVersion.V2
            ) -> None: ...

        def __repr__(self) -> str: ...


    class azure.cosmos.ThroughputPoller(LROPoller[ThroughputProperties]):

        def __init__(
                self, 
                client: OfferOperation, 
                initial_response: Optional[ThroughputProperties], 
                deserialization_callback: callable, 
                polling_method: PollingMethod
            ): ...

        def get_response_headers(self) -> Mapping[str, str]: ...


    class azure.cosmos.ThroughputProperties(_DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        is_replace_pending: bool

        def __init__(
                self, 
                offer_throughput: Optional[int] = None, 
                properties: Optional[CosmosDict] = None, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ...
            ) -> None: ...

        def get_response_headers(self) -> Mapping[str, Any]: ...


namespace azure.cosmos.aio

    class azure.cosmos.aio.AsyncThroughputPoller(AsyncLROPoller[ThroughputProperties]):

        def __init__(
                self, 
                client: OfferOperation, 
                initial_response: Optional[ThroughputProperties], 
                deserialization_callback: callable, 
                polling_method: AsyncPollingMethod
            ): ...

        def add_done_callback(self, func: Callable) -> None: ...

        def done(self) -> bool: ...

        def get_response_headers(self) -> Mapping[str, str]: ...

        async def result(self, timeout: Optional[float] = None) -> ThroughputProperties: ...

        async def wait(self, timeout: Optional[float] = None) -> None: ...


    class azure.cosmos.aio.ContainerProxy:
        id: str
        session_token: str

        def __getattr__(self, name): ...

        def __init__(
                self, 
                client_connection: CosmosClientConnection, 
                database_link: str, 
                id: str, 
                properties: Optional[dict[str, Any]] = None
            ) -> None: ...

        def __repr__(self) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def begin_replace_throughput(
                self, 
                throughput: Optional[Union[int, ThroughputProperties]] = None, 
                *, 
                content_type: Optional[str] = ..., 
                continuation_token: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> AsyncThroughputPoller: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def create_item(
                self, 
                body: Mapping[str, Any], 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                indexing_directive: Optional[int] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace_async
        @reject_item_conditions()
        async def delete_all_items_by_partition_key(
                self, 
                partition_key: PartitionKeyType, 
                *, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace_async
        async def delete_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def execute_item_batch(
                self, 
                batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ]], Tuple[str, Tuple[Any, ], dict[str, Any]]]], 
                partition_key: PartitionKeyType, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosList: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def feed_range_from_partition_key(self, partition_key: PartitionKeyType) -> CosmosDict: ...

        async def get_latest_session_token(
                self, 
                feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]], 
                target_feed_range: dict[str, Any]
            ) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def get_throughput(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Optional[ThroughputProperties]: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def is_feed_range_subset(
                self, 
                parent_feed_range: dict[str, Any], 
                child_feed_range: dict[str, Any]
            ) -> bool: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def patch_item(
                self, 
                item: Union[str, dict[str, Any]], 
                partition_key: PartitionKeyType, 
                patch_operations: list[dict[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                filter_predicate: Optional[str] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                patch_strategy: Optional[Literal[Auto, ServerSide, ClientSide]] = ..., 
                patch_tracking_id: Optional[Union[str, UUID]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: Optional[str] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_buffered_query_window: Optional[int] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                partition_key: PartitionKeyType, 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                query_plan_mode: Optional[Literal[LocalPreferred, GatewayOnly]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: Optional[str] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                feed_range: dict[str, Any], 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_buffered_query_window: Optional[int] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                query_plan_mode: Optional[Literal[LocalPreferred, GatewayOnly]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: Optional[str] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_buffered_query_window: Optional[int] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                query_plan_mode: Optional[Literal[LocalPreferred, GatewayOnly]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key: PartitionKeyType, 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                feed_range: dict[str, Any], 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: str, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def read(
                self, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                populate_partition_key_range_statistics: Optional[bool] = ..., 
                populate_quota_info: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def read_feed_ranges(
                self, 
                *, 
                force_refresh: bool = False, 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def read_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def read_items(
                self, 
                items: Sequence[Tuple[str, PartitionKeyType]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[list[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosList: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def replace_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                body: Union[Mapping[str, Any], str, bytes, bytearray], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def semantic_rerank(
                self, 
                *, 
                context: str, 
                documents: list[str], 
                options: Optional[dict[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def upsert_item(
                self, 
                body: Mapping[str, Any], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...


    class azure.cosmos.aio.CosmosClient: implements AsyncContextManager 

        def __getattr__(self, name): ...

        @validate_client_keywords(is_async=True, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
        def __init__(
                self, 
                url: str, 
                credential: Union[str, dict[str, str], AsyncTokenCredential], 
                *, 
                _fault_injection_rules: Optional[Sequence[Mapping[str, Any]]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                connection_mode: Optional[Literal[Gateway, 0]] = ..., 
                connection_policy: Optional[ConnectionPolicy] = ..., 
                diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = ..., 
                enable_compact_utf8_item_writes: bool = False, 
                excluded_locations: Union[Sequence[str], None, Unset] = UNSET, 
                headers: Optional[Mapping[str, str]] = ..., 
                logger: Optional[Logger] = ..., 
                no_response_on_write: Optional[bool] = ..., 
                preferred_locations: Union[Sequence[str], None, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                retry_throttle_total: Optional[int] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                throttle_retry_wait_threshold_seconds: Optional[int] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                user_agent_suffix: Optional[str] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        @classmethod
        @validate_client_keywords(is_async=True, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
        def from_connection_string(
                cls, 
                conn_str: str, 
                *, 
                _fault_injection_rules: Optional[Sequence[Mapping[str, Any]]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                connection_mode: Optional[Literal[Gateway, 0]] = ..., 
                connection_policy: Optional[ConnectionPolicy] = ..., 
                diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = ..., 
                enable_compact_utf8_item_writes: bool = False, 
                excluded_locations: Union[Sequence[str], None, Unset] = UNSET, 
                headers: Optional[Mapping[str, str]] = ..., 
                logger: Optional[Logger] = ..., 
                no_response_on_write: Optional[bool] = ..., 
                preferred_locations: Union[Sequence[str], None, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                retry_throttle_total: Optional[int] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                throttle_retry_wait_threshold_seconds: Optional[int] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                user_agent_suffix: Optional[str] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosClient: ...

        async def close(self) -> None: ...

        @overload
        async def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> DatabaseProxy: ...

        @overload
        async def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        async def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @overload
        async def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> DatabaseProxy: ...

        @overload
        async def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        async def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace_async
        async def delete_database(
                self, 
                database: Union[str, DatabaseProxy, dict[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        def get_database_client(self, database: Union[str, DatabaseProxy, Mapping[str, Any]]) -> DatabaseProxy: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def list_databases(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def query_databases(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosAsyncItemPaged: ...


    class azure.cosmos.aio.DatabaseProxy:
        id

        def __getattr__(self, name): ...

        def __init__(
                self, 
                client_connection: CosmosClientConnection, 
                id: str, 
                properties: Optional[dict[str, Any]] = None
            ) -> None: ...

        def __repr__(self) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def begin_replace_throughput(
                self, 
                throughput: Optional[Union[int, ThroughputProperties]] = None, 
                *, 
                content_type: Optional[str] = ..., 
                continuation_token: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> AsyncThroughputPoller: ...

        @overload
        async def create_container(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        async def create_container(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @overload
        async def create_container_if_not_exists(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        async def create_container_if_not_exists(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace_async
        async def delete_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        def get_container_client(self, container: Union[str, ContainerProxy, Mapping[str, Any]]) -> ContainerProxy: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def get_throughput(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Optional[ThroughputProperties]: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def list_containers(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def query_containers(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosAsyncItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace_async
        async def read(
                self, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @overload
        async def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                if_match: Optional[str] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        async def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                if_match: Optional[str] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...


namespace azure.cosmos.auth

    def azure.cosmos.auth.GetAuthorizationHeader(
            cosmos_client_connection, 
            verb, 
            path, 
            resource_id_or_fullname, 
            is_name_based, 
            resource_type, 
            headers
        ): ...


namespace azure.cosmos.container

    class azure.cosmos.container.ContainerProxy:
        container_link: str
        id: str

        def __getattr__(self, name): ...

        def __init__(
                self, 
                client_connection: CosmosClientConnection, 
                database_link: str, 
                id: str, 
                properties: Optional[dict[str, Any]] = None
            ) -> None: ...

        def __repr__(self) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def begin_replace_throughput(
                self, 
                throughput: Optional[Union[int, ThroughputProperties]] = None, 
                *, 
                content_type: Optional[str] = ..., 
                continuation_token: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> ThroughputPoller: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def create_item(
                self, 
                body: Mapping[str, Any], 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                indexing_directive: Optional[int] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        @reject_item_conditions()
        def delete_all_items_by_partition_key(
                self, 
                partition_key: PartitionKeyType, 
                *, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        def delete_item(
                self, 
                item: Union[Mapping[str, Any], str], 
                partition_key: PartitionKeyType, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def execute_item_batch(
                self, 
                batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ]], Tuple[str, Tuple[Any, ], dict[str, Any]]]], 
                partition_key: PartitionKeyType, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosList: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def feed_range_from_partition_key(self, partition_key: PartitionKeyType) -> CosmosDict: ...

        def get_latest_session_token(
                self, 
                feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]], 
                target_feed_range: dict[str, Any]
            ) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def get_throughput(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Optional[ThroughputProperties]: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def is_feed_range_subset(
                self, 
                parent_feed_range: dict[str, Any], 
                child_feed_range: dict[str, Any]
            ) -> bool: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def patch_item(
                self, 
                item: Union[str, dict[str, Any]], 
                partition_key: PartitionKeyType, 
                patch_operations: list[dict[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                filter_predicate: Optional[str] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                patch_strategy: Optional[Literal[Auto, ServerSide, ClientSide]] = ..., 
                patch_tracking_id: Optional[Union[str, UUID]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @overload
        def query_items(
                self, 
                query: str, 
                parameters: Optional[list[dict[str, object]]] = None, 
                partition_key: Optional[PartitionKeyType] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: Optional[str] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_buffered_query_window: Optional[int] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                query_plan_mode: Optional[Literal[LocalPreferred, GatewayOnly]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: Optional[str] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                feed_range: dict[str, Any], 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_buffered_query_window: Optional[int] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                query_plan_mode: Optional[Literal[LocalPreferred, GatewayOnly]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key: PartitionKeyType, 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                feed_range: dict[str, Any], 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: str, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                is_start_from_beginning: Optional[bool] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key_range_id: Optional[str] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read(
                self, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                populate_partition_key_range_statistics: Optional[bool] = ..., 
                populate_quota_info: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def read_feed_ranges(
                self, 
                *, 
                force_refresh: bool = False, 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read_items(
                self, 
                items: Sequence[Tuple[str, PartitionKeyType]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[list[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_fan_out: Optional[int] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosList: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def replace_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                body: Union[Mapping[str, Any], str, bytes, bytearray], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def semantic_rerank(
                self, 
                *, 
                context: str, 
                documents: list[str], 
                options: Optional[dict[str, Any]] = ...
            ) -> CosmosDict: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def upsert_item(
                self, 
                body: Mapping[str, Any], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                partition_key: Union[PartitionKeyType, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosDict: ...


namespace azure.cosmos.cosmos_client

    class azure.cosmos.cosmos_client.CosmosClient: implements ContextManager 

        def __getattr__(self, name): ...

        @validate_client_keywords(is_async=False, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
        def __init__(
                self, 
                url: str, 
                credential: Union[TokenCredential, str, dict[str, Any]], 
                *, 
                _fault_injection_rules: Optional[Sequence[Mapping[str, Any]]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                connection_mode: Optional[Literal[Gateway, 0]] = ..., 
                connection_policy: Optional[ConnectionPolicy] = ..., 
                diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = ..., 
                enable_compact_utf8_item_writes: bool = False, 
                excluded_locations: Union[Sequence[str], None, Unset] = UNSET, 
                headers: Optional[Mapping[str, str]] = ..., 
                logger: Optional[Logger] = ..., 
                no_response_on_write: Optional[bool] = ..., 
                preferred_locations: Union[Sequence[str], None, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                retry_throttle_total: Optional[int] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                throttle_retry_wait_threshold_seconds: Optional[int] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                user_agent_suffix: Optional[str] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        @classmethod
        @validate_client_keywords(is_async=False, credential_error=_CONNECTION_STRING_CREDENTIAL_ERROR)
        def from_connection_string(
                cls, 
                conn_str: str, 
                *, 
                _fault_injection_rules: Optional[Sequence[Mapping[str, Any]]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                connection_mode: Optional[Literal[Gateway, 0]] = ..., 
                connection_policy: Optional[ConnectionPolicy] = ..., 
                diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = ..., 
                enable_compact_utf8_item_writes: bool = False, 
                excluded_locations: Union[Sequence[str], None, Unset] = UNSET, 
                headers: Optional[Mapping[str, str]] = ..., 
                logger: Optional[Logger] = ..., 
                no_response_on_write: Optional[bool] = ..., 
                preferred_locations: Union[Sequence[str], None, Unset] = UNSET, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                retry_throttle_total: Optional[int] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                throttle_retry_wait_threshold_seconds: Optional[int] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                user_agent_suffix: Optional[str] = ..., 
                utf8_decoding_mode: Optional[Literal[Strict, Lossy]] = ...
            ) -> CosmosClient: ...

        def close(self) -> None: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> DatabaseProxy: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> DatabaseProxy: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                content_type: Optional[str] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        def delete_database(
                self, 
                database: Union[str, DatabaseProxy, Mapping[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        def get_database_client(self, database: Union[str, DatabaseProxy, Mapping[str, Any]]) -> DatabaseProxy: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def list_databases(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def query_databases(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...


namespace azure.cosmos.database

    class azure.cosmos.database.DatabaseProxy:
        id

        def __getattr__(self, name): ...

        def __init__(
                self, 
                client_connection: CosmosClientConnection, 
                id: str, 
                properties: Optional[dict[str, Any]] = None
            ) -> None: ...

        def __repr__(self) -> str: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def begin_replace_throughput(
                self, 
                throughput: Optional[Union[int, ThroughputProperties]] = None, 
                *, 
                content_type: Optional[str] = ..., 
                continuation_token: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> ThroughputPoller: ...

        @overload
        def create_container(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        def create_container(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @overload
        def create_container_if_not_exists(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        def create_container_if_not_exists(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                disable_ru_per_minute_usage: Optional[bool] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_enable_ru_per_minute_throughput: Optional[bool] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @validate_operation_keywords(DELETE_HEADERS)
        @distributed_trace
        def delete_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        def get_container_client(self, container: Union[str, ContainerProxy, Mapping[str, Any]]) -> ContainerProxy: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def get_throughput(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> Optional[ThroughputProperties]: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def list_containers(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(PAGER_HEADERS)
        @distributed_trace
        def query_containers(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                continuation: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                timeout_scope: Literal["page", "operation"] = "page", 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosItemPaged: ...

        @validate_operation_keywords(RESULT_HEADERS)
        @distributed_trace
        def read(
                self, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                content_type: Optional[str] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                if_none_match: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ...
            ) -> CosmosDict: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                if_match: Optional[str] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> ContainerProxy: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                access_condition: Optional[Mapping[str, str]] = ..., 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                content_type: Optional[str] = ..., 
                default_ttl: Optional[int] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                if_match: Optional[str] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                tracing_attributes: Optional[Mapping[str, Any]] = ..., 
                tracing_options: Optional[Mapping[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ...
            ) -> tuple[ContainerProxy, CosmosDict]: ...


namespace azure.cosmos.diagnostics

    @dataclass(frozen=True)
    class azure.cosmos.diagnostics.CosmosDiagnostics:
        activity_id: Optional[str]
        duration_ms: float
        operation_name: str
        request_count: Optional[int]
        status_code: Optional[int]
        sub_status_code: Optional[int]

        def __delattr__() -> None: ...

        def __eq__() -> None: ...

        def __hash__() -> None: ...

        def __init__(
                operation_name: str, 
                duration_ms: float, 
                status_code: Optional[int], 
                sub_status_code: Optional[int], 
                activity_id: Optional[str], 
                request_count: Optional[int]
            ) -> None: ...

        def __repr__() -> None: ...

        def __setattr__() -> None: ...

        def __str__(self) -> str: ...


namespace azure.cosmos.documents

    class azure.cosmos.documents.ConnectionMode:
        Gateway: Literal[0] = 0


    class azure.cosmos.documents.ConnectionPolicy:
        ConnectionMode: ConnectionMode
        ConnectionRetryConfiguration: Union[int, ConnectionRetryPolicy]
        EnableEndpointDiscovery: bool = True
        ExcludedLocations: list[str]
        PreferredLocations: list[str]
        RequestTimeout: int
        ResponsePayloadOnWriteDisabled: Union[bool, None]
        RetryNonIdempotentWrites: int
        RetryOptions: RetryOptions
        UseMultipleWriteLocations: bool = False

        def __init__(self) -> None: ...


    class azure.cosmos.documents.ConsistencyLevel:
        BoundedStaleness: Literal["BoundedStaleness"] = BoundedStaleness
        ConsistentPrefix: Literal["ConsistentPrefix"] = ConsistentPrefix
        Eventual: Literal["Eventual"] = Eventual
        Session: Literal["Session"] = Session
        Strong: Literal["Strong"] = Strong


    class azure.cosmos.documents.DataType:
        LineString: Literal["LineString"] = LineString
        MultiPolygon: Literal["MultiPolygon"] = MultiPolygon
        Number: Literal["Number"] = Number
        Point: Literal["Point"] = Point
        Polygon: Literal["Polygon"] = Polygon
        String: Literal["String"] = String


    class azure.cosmos.documents.IndexKind:
        Hash: Literal["Hash"] = Hash
        MultiHash: Literal["MultiHash"] = MultiHash
        Range: Literal["Range"] = Range


    class azure.cosmos.documents.IndexingDirective:
        Default: int = 0
        Exclude: int = 1
        Include: int = 2


    class azure.cosmos.documents.IndexingMode:
        Consistent: Literal["consistent"] = consistent
        Lazy: Literal["lazy"] = lazy
        NoIndex: Literal["none"] = none


    class azure.cosmos.documents.PartitionKind:
        Hash: Literal["Hash"] = Hash
        MultiHash: Literal["MultiHash"] = MultiHash


    class azure.cosmos.documents.RetryOptions:
        property FixedRetryIntervalInMilliseconds: Optional[int]    # Read-only
        property MaxRetryAttemptCount: int    # Read-only
        property MaxWaitTimeInSeconds: int    # Read-only
        FixedRetryIntervalInMilliseconds: int
        MaxRetryAttemptCount: int
        MaxWaitTimeInSeconds: int

        def __init__(
                self, 
                max_retry_attempt_count: int = 9, 
                fixed_retry_interval_in_milliseconds: Optional[int] = None, 
                max_wait_time_in_seconds: int = 30
            ): ...


    class azure.cosmos.documents.UserConsistencyPolicy(TypedDict, total=False):
        key "defaultConsistencyLevel": str
        key "maxStalenessIntervalInSeconds": int
        key "maxStalenessPrefix": int


namespace azure.cosmos.errors

    class azure.cosmos.errors.CosmosAccessConditionFailedError(CosmosHttpResponseError):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.errors.CosmosBatchOperationError(HttpResponseError, _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        error_index: int
        headers: dict[str, Any]
        message: str
        operation_responses: List[dict[str, Any]]
        status_code: int

        def __init__(
                self, 
                error_index: int = None, 
                headers: dict[str, Any] = None, 
                status_code: int = None, 
                message: str = None, 
                operation_responses: List[dict[str, Any]] = None, 
                **kwargs
            ): ...


    class azure.cosmos.errors.CosmosClientTimeoutError(AzureError, _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        headers: Mapping[str, str]
        patch_tracking_id: Optional[str]

        def __init__(
                self, 
                message = None, 
                **kwargs
            ): ...


    class azure.cosmos.errors.CosmosHttpResponseError(HttpResponseError, _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        patch_tracking_id: Optional[str]

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.errors.CosmosResourceExistsError(ResourceExistsError, CosmosHttpResponseError):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.errors.CosmosResourceNotFoundError(ResourceNotFoundError, CosmosHttpResponseError):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


namespace azure.cosmos.exceptions

    class azure.cosmos.exceptions.CosmosAccessConditionFailedError(CosmosHttpResponseError):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.exceptions.CosmosBatchOperationError(HttpResponseError, _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        error_index: int
        headers: dict[str, Any]
        message: str
        operation_responses: List[dict[str, Any]]
        status_code: int

        def __init__(
                self, 
                error_index: int = None, 
                headers: dict[str, Any] = None, 
                status_code: int = None, 
                message: str = None, 
                operation_responses: List[dict[str, Any]] = None, 
                **kwargs
            ): ...


    class azure.cosmos.exceptions.CosmosClientTimeoutError(AzureError, _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        headers: Mapping[str, str]
        patch_tracking_id: Optional[str]

        def __init__(
                self, 
                message = None, 
                **kwargs
            ): ...


    class azure.cosmos.exceptions.CosmosHttpResponseError(HttpResponseError, _DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        patch_tracking_id: Optional[str]

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.exceptions.CosmosResourceExistsError(ResourceExistsError, CosmosHttpResponseError):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.exceptions.CosmosResourceNotFoundError(ResourceNotFoundError, CosmosHttpResponseError):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


namespace azure.cosmos.http_constants

    class azure.cosmos.http_constants.CookieHeaders:
        SessionToken = x-ms-session-token


    class azure.cosmos.http_constants.Delimiters:
        ClientContinuationDelimiter = !!
        ClientContinuationFormat = {0}!!{1}


    class azure.cosmos.http_constants.HttpContextProperties:
        SubscriptionId = SubscriptionId


    class azure.cosmos.http_constants.HttpHeaderPreferenceTokens:
        PreferUnfilteredQueryResponse = PreferUnfilteredQueryResponse


    class azure.cosmos.http_constants.HttpHeaders:
        AIM = A-IM
        Accept = Accept
        AcceptCharset = Accept-Charset
        AcceptEncoding = Accept-Encoding
        AcceptLanguage = Accept-Language
        AcceptRanges = Accept-Ranges
        AccessControlAllowHeaders = Access-Control-Allow-Headers
        AccessControlAllowOrigin = Access-Control-Allow-Origin
        ActivityId = x-ms-activity-id
        AllowTentativeWrites = x-ms-cosmos-allow-tentative-writes
        AlternateContentPath = x-ms-alt-content-path
        Authorization = authorization
        AutoscaleSettings = x-ms-cosmos-offer-autopilot-settings
        CacheControl = Cache-Control
        ChangeFeedWireFormatVersion = x-ms-cosmos-changefeed-wire-format-version
        CharacterSet = CharacterSet
        ClientId = x-ms-client-id
        CollectionCurrentUsageInMb = x-ms-collection-usage-mb
        CollectionPartitionInfo = x-ms-collection-partition-info
        CollectionQuotaInMb = x-ms-collection-quota-mb
        CollectionServiceInfo = x-ms-collection-service-info
        ConsistencyLevel = x-ms-consistency-level
        ContentEncoding = Content-Encoding
        ContentLanguage = Content-Language
        ContentLength = Content-Length
        ContentLocation = Content-Location
        ContentMd5 = Content-Md5
        ContentPath = x-ms-content-path
        ContentRange = Content-Range
        ContentType = Content-Type
        Continuation = x-ms-continuation
        CorrelatedActivityId = x-ms-cosmos-correlated-activityid
        CosmosItemLsn = x-ms-cosmos-item-llsn
        CosmosLsn = x-ms-cosmos-llsn
        CosmosQuorumAckedLsn = x-ms-cosmos-quorum-acked-llsn
        CurrentEntityCount = x-ms-root-entity-current-count
        CurrentMediaStorageUsageInMB = x-ms-media-storage-usage-mb
        CurrentReplicaSetSize = x-ms-current-replica-set-size
        CurrentWriteQuorum = x-ms-current-write-quorum
        DedicatedGatewayCacheStaleness = x-ms-dedicatedgateway-max-age
        DisableRUPerMinuteUsage = x-ms-documentdb-disable-ru-per-minute-usage
        ETag = etag
        EmitVerboseTracesInQuery = x-ms-documentdb-query-emit-traces
        EnableCrossPartitionQuery = x-ms-documentdb-query-enablecrosspartition
        EnableScanInQuery = x-ms-documentdb-query-enable-scan
        EnableScriptLogging = x-ms-documentdb-script-enable-logging
        EndEpkString = x-ms-end-epk
        ForceRefresh = x-ms-force-refresh
        FullFidelityFeedHeaderValue = Full-Fidelity Feed
        FullUpgrade = x-ms-force-full-upgrade
        GatewayVersion = x-ms-gatewayversion
        GlobalCommittedLsn = x-ms-global-committed-lsn
        Host = Host
        HttpDate = date
        IfMatch = If-Match
        IfModified_since = If-Modified-Since
        IfNoneMatch = If-None-Match
        IfRange = If-Range
        IfUnmodifiedSince = If-Unmodified-Since
        IgnoreInProgressUpgrade = x-ms-ignore-inprogress-upgrade
        IncrementalFeedHeaderValue = Incremental Feed
        IndexTransformationProgress = x-ms-documentdb-collection-index-transformation-progress
        IndexUtilization = x-ms-cosmos-index-utilization
        IndexingDirective = x-ms-indexing-directive
        IntegratedCacheHit = x-ms-cosmos-cachehit
        IntendedCollectionRID = x-ms-cosmos-intended-collection-rid
        IsBatchAtomic = x-ms-cosmos-batch-atomic
        IsBatchRequest = x-ms-cosmos-is-batch-request
        IsCanary = x-ms-iscanary
        IsContinuationExpected = x-ms-documentdb-query-iscontinuationexpected
        IsFeedUnfiltered = x-ms-is-feed-unfiltered
        IsQuery = x-ms-documentdb-isquery
        IsQueryPlanRequest = x-ms-cosmos-is-query-plan-request
        IsRUPerMinuteUsed = x-ms-documentdb-is-ru-per-minute-used
        IsUpsert = x-ms-documentdb-is-upsert
        ItemCount = x-ms-item-count
        ItemLsn = x-ms-item-lsn
        KeepAlive = Keep-Alive
        KeyValueEncodingFormat = application/x-www-form-urlencoded
        LSN = lsn
        LastModified = Last-Modified
        LastStateChangeUtc = x-ms-last-state-change-utc
        LazyIndexingProgress = x-ms-documentdb-collection-lazy-indexing-progress
        Location = Location
        MaxEntityCount = x-ms-root-entity-max-count
        MaxForwards = Max-Forwards
        MaxMediaStorageUsageInMB = x-ms-max-media-storage-usage-mb
        MethodOverride = X-HTTP-Method
        NewResourceId = x-ms-new-resource-id
        NumberOfReadRegions = x-ms-number-of-read-regions
        OcpResourceProviderRegisteredUri = ocp-resourceprovider-registered-uri
        OfferIsRUPerMinuteThroughputEnabled = x-ms-offer-is-ru-per-minute-throughput-enabled
        OfferThroughput = x-ms-offer-throughput
        OfferType = x-ms-offer-type
        OnlyUpgradeNonSystemApplications = x-ms-only-upgrade-non-system-applications
        OnlyUpgradeSystemApplications = x-ms-only-upgrade-system-applications
        Origin = Origin
        PageSize = x-ms-max-item-count
        PartitionKey = x-ms-documentdb-partitionkey
        PartitionKeyDeletePending = x-ms-cosmos-is-partition-key-delete-pending
        PartitionKeyRangeID = x-ms-documentdb-partitionkeyrangeid
        PhysicalPartitionId = x-ms-cosmos-physical-partition-id
        PopulateIndexMetrics = x-ms-cosmos-populateindexmetrics
        PopulatePartitionKeyRangeStatistics = x-ms-documentdb-populatepartitionstatistics
        PopulateQueryAdvice = x-ms-cosmos-populatequeryadvice
        PopulateQueryMetrics = x-ms-documentdb-populatequerymetrics
        PopulateQuotaInfo = x-ms-documentdb-populatequotainfo
        PostTriggerExclude = x-ms-documentdb-post-trigger-exclude
        PostTriggerInclude = x-ms-documentdb-post-trigger-include
        Pragma = Pragma
        PreTriggerExclude = x-ms-documentdb-pre-trigger-exclude
        PreTriggerInclude = x-ms-documentdb-pre-trigger-include
        Prefer = Prefer
        PriorityLevel = x-ms-cosmos-priority-level
        ProxyAuthenticate = Proxy-Authenticate
        ProxyAuthorization = Proxy-Authorization
        Query = x-ms-documentdb-query
        QueryAdvice = x-ms-cosmos-query-advice
        QueryExecutionInfo = x-ms-cosmos-query-execution-info
        QueryMetrics = x-ms-documentdb-query-metrics
        QueryVersion = x-ms-cosmos-query-version
        QuorumAckedLsn = x-ms-quorum-acked-lsn
        ReadFeedKeyType = x-ms-read-key-type
        Referer = referer
        RequestCharge = x-ms-request-charge
        RequestDurationMs = x-ms-request-duration-ms
        RequestId = x-ms-request-id
        ResourceQuota = x-ms-resource-quota
        ResourceUsage = x-ms-resource-usage
        ResponseContinuationTokenLimitInKb = x-ms-documentdb-responsecontinuationtokenlimitinkb
        RetryAfter = Retry-After
        RetryAfterInMilliseconds = x-ms-retry-after-ms
        SDKSupportedCapabilities = x-ms-cosmos-sdk-supportedcapabilities
        SchemaVersion = x-ms-schemaversion
        ScriptLogResults = x-ms-documentdb-script-log-results
        SeparateMetaWithCrts = 2021-09-15
        Server = Server
        ServiceVersion = x-ms-serviceversion
        SessionToken = x-ms-session-token
        SetCookie = Set-Cookie
        ShouldBatchContinueOnError = x-ms-cosmos-batch-continue-on-error
        SimpleToken = SWT
        Slug = Slug
        StartEpkString = x-ms-start-epk
        StrictTransportSecurity = Strict-Transport-Security
        SubStatus = x-ms-substatus
        SupportedQueryFeatures = x-ms-cosmos-supported-query-features
        ThinClientProxyOperationType = x-ms-thinclient-proxy-operation-type
        ThinClientProxyResourceType = x-ms-thinclient-proxy-resource-type
        ThrottleRetryCount = x-ms-throttle-retry-count
        ThrottleRetryWaitTimeInMs = x-ms-throttle-retry-wait-time-ms
        ThroughputBucket = x-ms-cosmos-throughput-bucket
        TransferEncoding = Transfer-Encoding
        TransportRequestId = x-ms-transport-request-id
        UpgradeFabricRingCodeAndConfig = x-ms-upgrade-fabric-code-config
        UpgradeVerificationKind = x-ms-upgrade-verification-kind
        UseMasterCollectionResolver = x-ms-use-master-collection-resolver
        UserAgent = User-Agent
        Version = x-ms-version
        WrapAssertion = wrap_assertion
        WrapAssertionFormat = wrap_assertion_format
        WrapScope = wrap_scope
        WwwAuthenticate = Www-Authenticate
        XDate = x-ms-date
        XpRole = x-ms-xp-role


    class azure.cosmos.http_constants.HttpListenerErrorCodes:
        ERROR_CONNECTION_INVALID = 1229
        ERROR_OPERATION_ABORTED = 995


    class azure.cosmos.http_constants.HttpMethods:
        Delete = DELETE
        Get = GET
        Head = HEAD
        Options = OPTIONS
        Post = POST
        Put = PUT


    class azure.cosmos.http_constants.HttpStatusDescriptions:
        Accepted = Accepted
        BadGateway = Bad Gateway
        BadRequest = Bad Request
        Conflict = Conflict
        Created = Created
        Forbidden = Forbidden
        GatewayTimeout = Gateway timed out
        Gone = Gone
        InternalServerError = Internal Server Error
        LengthRequired = Length Required
        MethodNotAllowed = MethodNotAllowed
        NoContent = No Content
        NotAcceptable = Not Acceptable
        NotFound = Not Found
        NotModified = Not Modified
        OK = Ok
        PreconditionFailed = Precondition Failed
        RequestEntityTooLarge = Request Entity Too Large
        RequestTimeout = Request timed out
        RetryWith = Retry the request
        ServiceUnavailable = Service Unavailable
        TooManyRequests = Too Many Requests
        Unauthorized = Unauthorized
        UnsupportedMediaType = Unsupported Media Type


    class azure.cosmos.http_constants.QueryStrings:
        ContentView = contentview
        Filter = $filter
        GenerateId = $generateFor
        GenerateIdBatchSize = $batchSize
        Generic = generic
        GetChildResourcePartitions = $getChildResourcePartitions
        Query = query
        RootIndex = $rootIndex
        SQLQueryType = sql
        Url = $resolveFor


    class azure.cosmos.http_constants.ResourceType:
        Attachment = attachments
        Collection = colls
        Database = dbs
        DatabaseAccount = databaseaccount
        Document = docs
        Offer = offers
        PartitionKey = partitionkey
        PartitionKeyRange = pkranges
        Schema = schemas
        StoredProcedure = sprocs
        Topology = topology
        Trigger = triggers
        UserDefinedFunction = udfs

        @staticmethod
        def IsCollectionChild(resourceType: str) -> bool: ...


    class azure.cosmos.http_constants.SDKSupportedCapabilities:
        NONE = 0
        PARTITION_MERGE = 1


    class azure.cosmos.http_constants.StatusCodes:
        ACCEPTED = 202
        BAD_REQUEST = 400
        CONFLICT = 409
        CREATED = 201
        FAILED_DEPENDENCY = 424
        FORBIDDEN = 403
        GONE = 410
        INTERNAL_SERVER_ERROR = 500
        METHOD_NOT_ALLOWED = 405
        NOT_FOUND = 404
        NOT_MODIFIED = 304
        NO_CONTENT = 204
        OK = 200
        OPERATION_CANCELLED = 1201
        OPERATION_PAUSED = 1200
        PRECONDITION_FAILED = 412
        REQUEST_ENTITY_TOO_LARGE = 413
        REQUEST_TIMEOUT = 408
        RETRY_WITH = 449
        SERVICE_UNAVAILABLE = 503
        TOO_MANY_REQUESTS = 429
        UNAUTHORIZED = 401


    class azure.cosmos.http_constants.SubStatusCodes:
        AAD_REQUEST_NOT_AUTHORIZED = 5300
        CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED = 20118
        COLLECTION_RID_MISMATCH = 1024
        COMPLETING_PARTITION_MIGRATION = 1008
        COMPLETING_SPLIT = 1007
        CONFLICT_WITH_CONTROL_PLANE = 1006
        CONTAINER_CREATE_IN_PROGRESS = 1013
        CROSS_PARTITION_QUERY_NOT_SERVABLE = 1004
        DATABASE_ACCOUNT_NOT_FOUND = 1008
        INSUFFICIENT_BINDABLE_PARTITIONS = 1007
        NAME_CACHE_IS_STALE = 1000
        OWNER_RESOURCE_NOT_FOUND = 1003
        PARTITION_KEY_MISMATCH = 1001
        PARTITION_KEY_RANGE_GONE = 1002
        PROVISION_LIMIT_REACHED = 1005
        READ_SESSION_NOTAVAILABLE = 1002
        REDUNDANT_COLLECTION_PUT = 1009
        ROUTING_MAP_SNAPSHOT_INCONSISTENT = 21015
        SHARED_THROUGHPUT_DATABASE_QUOTA_EXCEEDED = 1010
        SHARED_THROUGHPUT_OFFER_GROW_NOT_NEEDED = 1011
        THROUGHPUT_OFFER_NOT_FOUND = 10004
        UNKNOWN = 0
        WRITE_FORBIDDEN = 3


    class azure.cosmos.http_constants.Versions:
        CurrentVersion = 2020-07-15
        QueryVersion = 1.0
        SDKName = azure-cosmos


namespace azure.cosmos.offer

    class azure.cosmos.offer.Offer(_DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        is_replace_pending: bool

        def __init__(
                self, 
                offer_throughput: Optional[int] = None, 
                properties: Optional[CosmosDict] = None, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ...
            ) -> None: ...

        def get_response_headers(self) -> Mapping[str, Any]: ...


    class azure.cosmos.offer.ThroughputProperties(_DiagnosticsMixin):
        property diagnostics: Optional[CosmosDiagnostics]    # Read-only
        is_replace_pending: bool

        def __init__(
                self, 
                offer_throughput: Optional[int] = None, 
                properties: Optional[CosmosDict] = None, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ...
            ) -> None: ...

        def get_response_headers(self) -> Mapping[str, Any]: ...


namespace azure.cosmos.partition_key

    class azure.cosmos.partition_key.NonePartitionKeyValue:


    class azure.cosmos.partition_key.NullPartitionKeyValue:


    class azure.cosmos.partition_key.PartitionKey(dict):
        property kind: Literal["MultiHash", "Hash"]
        property path: str
        property version: int
        kind: str
        path: str
        version: int

        @overload
        def __init__(
                self, 
                path: list[str], 
                *, 
                kind: Literal["MultiHash"] = "MultiHash", 
                version: int = _PartitionKeyVersion.V2
            ) -> None: ...

        @overload
        def __init__(
                self, 
                path: str, 
                *, 
                kind: Literal["Hash"] = "Hash", 
                version: int = _PartitionKeyVersion.V2
            ) -> None: ...

        def __repr__(self) -> str: ...


namespace azure.cosmos.runtime

    @dataclass(frozen=True, kw_only=True)
    class azure.cosmos.runtime.ConnectionPoolOptions:
        connection_timeout: Optional[float]
        data_http_request_timeout: Optional[float]
        idle_connection_timeout: Optional[float]
        max_idle_connections_per_endpoint: Optional[int]
        metadata_http_request_timeout: Optional[float]
        proxy_allowed: Optional[bool]

        def __delattr__() -> None: ...

        def __eq__() -> None: ...

        def __hash__() -> None: ...

        def __init__(
                self, 
                *, 
                connection_timeout: Optional[float] = ..., 
                data_http_request_timeout: Optional[float] = ..., 
                idle_connection_timeout: Optional[float] = ..., 
                max_idle_connections_per_endpoint: Optional[int] = ..., 
                metadata_http_request_timeout: Optional[float] = ..., 
                proxy_allowed: Optional[bool] = ...
            ) -> None: ...

        def __post_init__(self) -> None: ...

        def __repr__() -> None: ...

        def __setattr__() -> None: ...


    @dataclass(frozen=True, init=False, eq=False)
    class azure.cosmos.runtime.CosmosRuntime:
        connection_pool: ConnectionPoolOptions

        def __delattr__() -> None: ...

        def __init__(self) -> None: ...

        def __repr__() -> None: ...

        def __setattr__() -> None: ...

        @classmethod
        def create(
                cls, 
                *, 
                connection_pool: Optional[ConnectionPoolOptions] = ...
            ) -> CosmosRuntime: ...

        @classmethod
        async def create_async(
                cls, 
                *, 
                connection_pool: Optional[ConnectionPoolOptions] = ...
            ) -> CosmosRuntime: ...


```