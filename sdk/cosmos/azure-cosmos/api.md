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

        def __init__(self, **kwargs): ...

        def send(self, request: PipelineRequest) -> PipelineResponse: ...


    class azure.cosmos.ConsistencyLevel:
        BoundedStaleness: Literal["BoundedStaleness"] = BoundedStaleness
        ConsistentPrefix: Literal["ConsistentPrefix"] = ConsistentPrefix
        Eventual: Literal["Eventual"] = Eventual
        Session: Literal["Session"] = Session
        Strong: Literal["Strong"] = Strong


    class azure.cosmos.ContainerProxy(_HasLastResponseHeaders):
        property last_response_headers: CaseInsensitiveDict    # Read-only
        container_link: str
        id: str

        def __init__(
                self, 
                response_state: ClientLastResponseHeaders, 
                database_link: str, 
                id: str, 
                properties: Optional[dict[str, Any]] = None, 
                *, 
                _client_context: Optional[CosmosClientContext[CosmosBackend]] = ..., 
                _inference_client: Optional[InferenceClient[TokenCredential, _InferenceService]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        @trace_operation(binding_operation='create_item')
        def create_item(
                self, 
                body: dict[str, Any], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                enable_automatic_id_generation: bool = False, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                indexing_directive: Optional[int] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation(binding_operation='delete_all_items_by_partition_key')
        def delete_all_items_by_partition_key(
                self, 
                partition_key: PartitionKeyType, 
                *, 
                response_hook: Optional[Callable[[Mapping[str, str], None], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        @trace_operation(binding_operation='delete_item')
        def delete_item(
                self, 
                item: Union[Mapping[str, Any], str], 
                partition_key: PartitionKeyType, 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], None], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        @trace_operation(binding_operation='execute_item_batch')
        def execute_item_batch(
                self, 
                batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ]], Tuple[str, Tuple[Any, ], dict[str, Any]]]], 
                partition_key: PartitionKeyType, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], list[dict[str, Any]]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosList: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_container', 'feed_range_from_partition_key'), ('feed_range_from_partition_key', ))))
        def feed_range_from_partition_key(self, partition_key: PartitionKeyType) -> dict[str, Any]: ...

        @trace_operation(binding_operation=())
        def get_latest_session_token(
                self, 
                feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]], 
                target_feed_range: dict[str, Any]
            ) -> str: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_container', 'get_throughput', 'read_container', 'get_throughput'), ('get_throughput', 'read_container', 'get_throughput'))))
        def get_throughput(
                self, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @trace_operation(binding_operation='is_feed_range_subset')
        def is_feed_range_subset(
                self, 
                parent_feed_range: dict[str, Any], 
                child_feed_range: dict[str, Any]
            ) -> bool: ...

        @trace_operation(binding_operation='patch_item')
        def patch_item(
                self, 
                item: Union[str, dict[str, Any]], 
                partition_key: PartitionKeyType, 
                patch_operations: list[dict[str, Any]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                filter_predicate: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @overload
        def query_items(
                self, 
                query: str, 
                parameters: Optional[list[dict[str, object]]] = None, 
                partition_key: Optional[PartitionKeyType] = None, 
                enable_cross_partition_query: Optional[bool] = None, 
                max_item_count: Optional[int] = None, 
                enable_scan_in_query: Optional[bool] = None, 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_cross_partition_query: Optional[bool] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                feed_range: dict[str, Any], 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key: PartitionKeyType, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                feed_range: dict[str, Any], 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: str, 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @trace_operation(binding_operation='read_container')
        def read(
                self, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                populate_partition_key_range_statistics: Optional[bool] = ..., 
                populate_quota_info: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], Optional[dict[str, Any]]], None]] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @distributed_trace
        def read_all_items(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def read_feed_ranges(
                self, 
                *, 
                force_refresh: bool = False, 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosItemPaged: ...

        @trace_operation(binding_operation='read_item')
        def read_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation(binding_operation=RepeatedBinding('read_items'))
        def read_items(
                self, 
                items: Sequence[Tuple[str, PartitionKeyType]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[list[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosList: ...

        @trace_operation(binding_operation='replace_item')
        def replace_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                body: dict[str, Any], 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_container', 'get_throughput', 'replace_throughput'), ('read_container', 'get_throughput', 'read_container', 'get_throughput', 'replace_throughput'), ('get_throughput', 'replace_throughput'), ('get_throughput', 'read_container', 'get_throughput', 'replace_throughput'))))
        def replace_throughput(
                self, 
                throughput: Union[int, ThroughputProperties], 
                *, 
                response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @distributed_trace
        def semantic_rerank(
                self, 
                *, 
                context: str, 
                documents: list[str], 
                options: Optional[dict[str, Any]] = ...
            ) -> CosmosDict: ...

        @trace_operation(binding_operation='upsert_item')
        def upsert_item(
                self, 
                body: Mapping[str, Any], 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...


    class azure.cosmos.CosmosClient(_HasLastResponseHeaders): implements ContextManager 
        property last_response_headers: CaseInsensitiveDict    # Read-only

        @unwind_client_construction
        def __init__(
                self, 
                url: str, 
                credential: Union[TokenCredential, str, dict[str, Any]], 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                **kwargs
            ) -> None: ...

        def __repr__(self) -> str: ...

        @classmethod
        def from_connection_string(
                cls, 
                conn_str: str, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                **kwargs: Any
            ) -> CosmosClient: ...

        def close(self) -> None: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> DatabaseProxy: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> DatabaseProxy: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @trace_operation(binding_operation='delete_database')
        def delete_database(
                self, 
                database: Union[str, DatabaseProxy, Mapping[str, Any]], 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: MatchConditions = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> None: ...

        def get_database_client(self, database: Union[str, DatabaseProxy, Mapping[str, Any]]) -> DatabaseProxy: ...

        @distributed_trace
        def list_databases(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def query_databases(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Any]: ...


    class azure.cosmos.CosmosDict(dict[str, Any]):

        def __init__(
                self, 
                original_dict: Optional[Mapping[str, Any]], 
                /, 
                *, 
                response_headers: CaseInsensitiveDict
            ) -> None: ...

        def get_response_headers(self) -> CaseInsensitiveDict: ...


    class azure.cosmos.CosmosList(list[dict[str, Any]]):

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


    class azure.cosmos.DatabaseAccount:
        property ReadableLocations: list[dict[str, str]]    # Read-only
        property WritableLocations: list[dict[str, str]]    # Read-only
        ConsistencyPolicy: dict[str, Any]
        CurrentMediaStorageUsageInMB: int
        DatabaseLink: str
        EnableMultipleWritableLocations: boolean
        MaxMediaStorageUsageInMB: int
        MediaLink: str

        def __init__(self) -> None: ...


    class azure.cosmos.DatabaseProxy(_HasLastResponseHeaders):
        property last_response_headers: CaseInsensitiveDict    # Read-only
        id

        def __init__(
                self, 
                response_state: ClientLastResponseHeaders, 
                id: str, 
                properties: Optional[dict[str, Any]] = None, 
                *, 
                _client_context: Optional[CosmosClientContext[CosmosBackend]] = ..., 
                _inference_client: Optional[InferenceClient[TokenCredential, _InferenceService]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[False] = False, 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[True], 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[False] = False, 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[True], 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @trace_operation(binding_operation='delete_container')
        def delete_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                response_hook: Callable[[Mapping[str, str], None], None] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> None: ...

        def get_container_client(self, container: Union[str, ContainerProxy, Mapping[str, Any]]) -> ContainerProxy: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_database', 'get_throughput'), ('get_throughput', ))))
        def get_throughput(
                self, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @distributed_trace
        def list_containers(
                self, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], ItemPaged[dict[str, Any]]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def query_containers(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], ItemPaged[Any]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Any]: ...

        @trace_operation(binding_operation='read_database')
        def read(
                self, 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: MatchConditions = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Callable[[Mapping[str, Any], Optional[dict[str, Any]]], None] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                return_properties: Literal[False] = False, 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> ContainerProxy: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                return_properties: Literal[True], 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_database', 'get_throughput', 'replace_throughput'), ('get_throughput', 'replace_throughput'))))
        def replace_throughput(
                self, 
                throughput: Union[int, ThroughputProperties], 
                *, 
                response_hook: Optional[Callable] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...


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


    class azure.cosmos.Offer:

        def __init__(
                self, 
                *args, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ..., 
                offer_throughput: Optional[int] = ..., 
                **kwargs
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


    class azure.cosmos.ThroughputProperties:

        def __init__(
                self, 
                *args, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ..., 
                offer_throughput: Optional[int] = ..., 
                **kwargs
            ) -> None: ...

        def get_response_headers(self) -> Mapping[str, Any]: ...


namespace azure.cosmos.aio

    class azure.cosmos.aio.ContainerProxy(_HasLastResponseHeaders):
        property last_response_headers: CaseInsensitiveDict    # Read-only
        id: str
        session_token: str

        def __init__(
                self, 
                response_state: ClientLastResponseHeaders, 
                database_link: str, 
                id: str, 
                properties: Optional[dict[str, Any]] = None, 
                *, 
                _client_context: Optional[CosmosClientContext[AsyncCosmosBackend]] = ..., 
                _inference_client: Optional[InferenceClient[AsyncTokenCredential, _InferenceService]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        @trace_operation_async(binding_operation='create_item')
        async def create_item(
                self, 
                body: dict[str, Any], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                enable_automatic_id_generation: bool = False, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                indexing_directive: Optional[int] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation_async(binding_operation='delete_all_items_by_partition_key')
        async def delete_all_items_by_partition_key(
                self, 
                partition_key: PartitionKeyType, 
                *, 
                response_hook: Optional[Callable[[Mapping[str, str], None], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        @trace_operation_async(binding_operation='delete_item')
        async def delete_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], None], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        @trace_operation_async(binding_operation='execute_item_batch')
        async def execute_item_batch(
                self, 
                batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ]], Tuple[str, Tuple[Any, ], dict[str, Any]]]], 
                partition_key: PartitionKeyType, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosList: ...

        @trace_operation_async(binding_operation=BindingAlternatives((('read_container', 'feed_range_from_partition_key'), ('feed_range_from_partition_key', ))))
        async def feed_range_from_partition_key(self, partition_key: PartitionKeyType) -> dict[str, Any]: ...

        @trace_operation_async(binding_operation=())
        async def get_latest_session_token(
                self, 
                feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]], 
                target_feed_range: dict[str, Any]
            ) -> str: ...

        @trace_operation_async(binding_operation=BindingAlternatives((('read_container', 'get_throughput', 'read_container', 'get_throughput'), ('get_throughput', 'read_container', 'get_throughput'))))
        async def get_throughput(
                self, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @trace_operation_async(binding_operation='is_feed_range_subset')
        async def is_feed_range_subset(
                self, 
                parent_feed_range: dict[str, Any], 
                child_feed_range: dict[str, Any]
            ) -> bool: ...

        @trace_operation_async(binding_operation='patch_item')
        async def patch_item(
                self, 
                item: Union[str, dict[str, Any]], 
                partition_key: PartitionKeyType, 
                patch_operations: list[dict[str, Any]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                filter_predicate: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                partition_key: PartitionKeyType, 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                feed_range: dict[str, Any], 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosAsyncItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key: PartitionKeyType, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                feed_range: dict[str, Any], 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: str, 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], dict[str, Any]], None]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[dict[str, Any]]: ...

        @trace_operation_async(binding_operation='read_container')
        async def read(
                self, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                populate_partition_key_range_statistics: Optional[bool] = ..., 
                populate_quota_info: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], Optional[dict[str, Any]]], None]] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @distributed_trace
        def read_all_items(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def read_feed_ranges(
                self, 
                *, 
                force_refresh: bool = False, 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosAsyncItemPaged: ...

        @trace_operation_async(binding_operation='read_item')
        async def read_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation_async(binding_operation=RepeatedBinding('read_items'))
        async def read_items(
                self, 
                items: Sequence[Tuple[str, PartitionKeyType]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[list[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosList: ...

        @trace_operation_async(binding_operation='replace_item')
        async def replace_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                body: dict[str, Any], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation_async(binding_operation=BindingAlternatives((('read_container', 'get_throughput', 'replace_throughput'), ('read_container', 'get_throughput', 'read_container', 'get_throughput', 'replace_throughput'), ('get_throughput', 'replace_throughput'), ('get_throughput', 'read_container', 'get_throughput', 'replace_throughput'))))
        async def replace_throughput(
                self, 
                throughput: Union[int, ThroughputProperties], 
                *, 
                response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @distributed_trace_async
        async def semantic_rerank(
                self, 
                *, 
                context: str, 
                documents: list[str], 
                options: Optional[dict[str, Any]] = ...
            ) -> CosmosDict: ...

        @trace_operation_async(binding_operation='upsert_item')
        async def upsert_item(
                self, 
                body: Mapping[str, Any], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...


    class azure.cosmos.aio.CosmosClient(_HasLastResponseHeaders): implements AsyncContextManager 
        property last_response_headers: CaseInsensitiveDict    # Read-only

        @unwind_client_construction
        def __init__(
                self, 
                url: str, 
                credential: Union[str, dict[str, str], AsyncTokenCredential], 
                *, 
                availability_strategy: Union[bool, dict[str, Any]] = False, 
                read_consistency_strategy: Optional[str] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                **kwargs: Any
            ) -> None: ...

        def __repr__(self) -> str: ...

        @classmethod
        def from_connection_string(
                cls, 
                conn_str: str, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                **kwargs: Any
            ) -> CosmosClient: ...

        async def close(self) -> None: ...

        @overload
        async def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> DatabaseProxy: ...

        @overload
        async def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        async def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @overload
        async def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> DatabaseProxy: ...

        @overload
        async def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        async def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @trace_operation_async(binding_operation='delete_database')
        async def delete_database(
                self, 
                database: Union[str, DatabaseProxy, dict[str, Any]], 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: MatchConditions = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> None: ...

        def get_database_client(self, database: Union[str, DatabaseProxy, Mapping[str, Any]]) -> DatabaseProxy: ...

        @distributed_trace
        def list_databases(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def query_databases(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[Any]: ...


    class azure.cosmos.aio.DatabaseProxy(_HasLastResponseHeaders):
        property last_response_headers: CaseInsensitiveDict    # Read-only
        id

        def __init__(
                self, 
                response_state: ClientLastResponseHeaders, 
                id: str, 
                properties: Optional[dict[str, Any]] = None, 
                *, 
                _client_context: Optional[CosmosClientContext[AsyncCosmosBackend]] = ..., 
                _inference_client: Optional[InferenceClient[AsyncTokenCredential, _InferenceService]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        @overload
        async def create_container(
                self, 
                id: str, 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                change_feed_policy: Optional[dict[str, Any]] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, str]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[False] = False, 
                unique_key_policy: Optional[dict[str, str]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                conflict_resolution_policy: Optional[dict[str, str]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[True], 
                unique_key_policy: Optional[dict[str, str]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                conflict_resolution_policy: Optional[dict[str, str]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[False] = False, 
                unique_key_policy: Optional[dict[str, str]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                conflict_resolution_policy: Optional[dict[str, str]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[True], 
                unique_key_policy: Optional[dict[str, str]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @trace_operation_async(binding_operation='delete_container')
        async def delete_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                response_hook: Callable[[Mapping[str, str], None], None] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> None: ...

        def get_container_client(self, container: Union[str, ContainerProxy, Mapping[str, Any]]) -> ContainerProxy: ...

        @trace_operation_async(binding_operation=BindingAlternatives((('read_database', 'get_throughput'), ('get_throughput', ))))
        async def get_throughput(
                self, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @distributed_trace
        def list_containers(
                self, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], AsyncItemPaged[dict[str, Any]]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def query_containers(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], AsyncItemPaged[Any]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[Any]: ...

        @trace_operation_async(binding_operation='read_database')
        async def read(
                self, 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: MatchConditions = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Callable[[Mapping[str, Any], Optional[dict[str, Any]]], None] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @overload
        async def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                return_properties: Literal[False] = False, 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> ContainerProxy: ...

        @overload
        async def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                return_properties: Literal[True], 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @trace_operation_async(binding_operation=BindingAlternatives((('read_database', 'get_throughput', 'replace_throughput'), ('get_throughput', 'replace_throughput'))))
        async def replace_throughput(
                self, 
                throughput: Union[int, ThroughputProperties], 
                *, 
                response_hook: Callable[[dict[str, str], dict[str, Any]], None] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...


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

    class azure.cosmos.container.ContainerProxy(_HasLastResponseHeaders):
        property last_response_headers: CaseInsensitiveDict    # Read-only
        container_link: str
        id: str

        def __init__(
                self, 
                response_state: ClientLastResponseHeaders, 
                database_link: str, 
                id: str, 
                properties: Optional[dict[str, Any]] = None, 
                *, 
                _client_context: Optional[CosmosClientContext[CosmosBackend]] = ..., 
                _inference_client: Optional[InferenceClient[TokenCredential, _InferenceService]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        @trace_operation(binding_operation='create_item')
        def create_item(
                self, 
                body: dict[str, Any], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                enable_automatic_id_generation: bool = False, 
                excluded_locations: Optional[Sequence[str]] = ..., 
                indexing_directive: Optional[int] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation(binding_operation='delete_all_items_by_partition_key')
        def delete_all_items_by_partition_key(
                self, 
                partition_key: PartitionKeyType, 
                *, 
                response_hook: Optional[Callable[[Mapping[str, str], None], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        @trace_operation(binding_operation='delete_item')
        def delete_item(
                self, 
                item: Union[Mapping[str, Any], str], 
                partition_key: PartitionKeyType, 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], None], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        @trace_operation(binding_operation='execute_item_batch')
        def execute_item_batch(
                self, 
                batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ]], Tuple[str, Tuple[Any, ], dict[str, Any]]]], 
                partition_key: PartitionKeyType, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], list[dict[str, Any]]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosList: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_container', 'feed_range_from_partition_key'), ('feed_range_from_partition_key', ))))
        def feed_range_from_partition_key(self, partition_key: PartitionKeyType) -> dict[str, Any]: ...

        @trace_operation(binding_operation=())
        def get_latest_session_token(
                self, 
                feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]], 
                target_feed_range: dict[str, Any]
            ) -> str: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_container', 'get_throughput', 'read_container', 'get_throughput'), ('get_throughput', 'read_container', 'get_throughput'))))
        def get_throughput(
                self, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @trace_operation(binding_operation='is_feed_range_subset')
        def is_feed_range_subset(
                self, 
                parent_feed_range: dict[str, Any], 
                child_feed_range: dict[str, Any]
            ) -> bool: ...

        @trace_operation(binding_operation='patch_item')
        def patch_item(
                self, 
                item: Union[str, dict[str, Any]], 
                partition_key: PartitionKeyType, 
                patch_operations: list[dict[str, Any]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                filter_predicate: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @overload
        def query_items(
                self, 
                query: str, 
                parameters: Optional[list[dict[str, object]]] = None, 
                partition_key: Optional[PartitionKeyType] = None, 
                enable_cross_partition_query: Optional[bool] = None, 
                max_item_count: Optional[int] = None, 
                enable_scan_in_query: Optional[bool] = None, 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosItemPaged: ...

        @overload
        def query_items(
                self, 
                query: str, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation_token_limit: Optional[int] = ..., 
                enable_cross_partition_query: Optional[bool] = ..., 
                enable_scan_in_query: Optional[bool] = ..., 
                feed_range: dict[str, Any], 
                full_text_score_scope: Optional[Literal[Local, Global]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, object]]] = ..., 
                populate_index_metrics: Optional[bool] = ..., 
                populate_query_advice: Optional[bool] = ..., 
                populate_query_metrics: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosItemPaged: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                partition_key: PartitionKeyType, 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                feed_range: dict[str, Any], 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                continuation: str, 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @overload
        def query_items_change_feed(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                max_item_count: Optional[int] = ..., 
                mode: Optional[Literal[LatestVersion, AllVersionsAndDeletes]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                start_time: Optional[Union[datetime, Literal[Now, Beginning]]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @trace_operation(binding_operation='read_container')
        def read(
                self, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                populate_partition_key_range_statistics: Optional[bool] = ..., 
                populate_quota_info: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], Optional[dict[str, Any]]], None]] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @distributed_trace
        def read_all_items(
                self, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                max_item_count: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def read_feed_ranges(
                self, 
                *, 
                force_refresh: bool = False, 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosItemPaged: ...

        @trace_operation(binding_operation='read_item')
        def read_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                partition_key: PartitionKeyType, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                max_integrated_cache_staleness_in_ms: Optional[int] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation(binding_operation=RepeatedBinding('read_items'))
        def read_items(
                self, 
                items: Sequence[Tuple[str, PartitionKeyType]], 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                excluded_locations: Optional[list[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosList: ...

        @trace_operation(binding_operation='replace_item')
        def replace_item(
                self, 
                item: Union[str, Mapping[str, Any]], 
                body: dict[str, Any], 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_container', 'get_throughput', 'replace_throughput'), ('read_container', 'get_throughput', 'read_container', 'get_throughput', 'replace_throughput'), ('get_throughput', 'replace_throughput'), ('get_throughput', 'read_container', 'get_throughput', 'replace_throughput'))))
        def replace_throughput(
                self, 
                throughput: Union[int, ThroughputProperties], 
                *, 
                response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @distributed_trace
        def semantic_rerank(
                self, 
                *, 
                context: str, 
                documents: list[str], 
                options: Optional[dict[str, Any]] = ...
            ) -> CosmosDict: ...

        @trace_operation(binding_operation='upsert_item')
        def upsert_item(
                self, 
                body: Mapping[str, Any], 
                populate_query_metrics: Optional[bool] = None, 
                *, 
                availability_strategy: Optional[Union[bool, dict[str, Any]]] = ..., 
                etag: Optional[str] = ..., 
                excluded_locations: Optional[Sequence[str]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                no_response: Optional[bool] = ..., 
                priority: Optional[Literal[High, Low]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = ..., 
                retry_write: Optional[int] = ..., 
                session_token: Optional[str] = ..., 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...


namespace azure.cosmos.cosmos_client

    class azure.cosmos.cosmos_client.CosmosClient(_HasLastResponseHeaders): implements ContextManager 
        property last_response_headers: CaseInsensitiveDict    # Read-only

        @unwind_client_construction
        def __init__(
                self, 
                url: str, 
                credential: Union[TokenCredential, str, dict[str, Any]], 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                runtime: Optional[CosmosRuntime] = ..., 
                **kwargs
            ) -> None: ...

        def __repr__(self) -> str: ...

        @classmethod
        def from_connection_string(
                cls, 
                conn_str: str, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                **kwargs: Any
            ) -> CosmosClient: ...

        def close(self) -> None: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> DatabaseProxy: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[False] = False, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> DatabaseProxy: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: Literal[True], 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> tuple[DatabaseProxy, CosmosDict]: ...

        @overload
        def create_database_if_not_exists(
                self, 
                id: str, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = ..., 
                return_properties: bool, 
                throughput_bucket: Optional[int] = ..., 
                **kwargs: Any
            ) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]: ...

        @trace_operation(binding_operation='delete_database')
        def delete_database(
                self, 
                database: Union[str, DatabaseProxy, Mapping[str, Any]], 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: MatchConditions = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> None: ...

        def get_database_client(self, database: Union[str, DatabaseProxy, Mapping[str, Any]]) -> DatabaseProxy: ...

        @distributed_trace
        def list_databases(
                self, 
                *, 
                content_type: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def query_databases(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any]], None]] = ..., 
                throughput_bucket: Optional[int] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Any]: ...


namespace azure.cosmos.database

    class azure.cosmos.database.DatabaseProxy(_HasLastResponseHeaders):
        property last_response_headers: CaseInsensitiveDict    # Read-only
        id

        def __init__(
                self, 
                response_state: ClientLastResponseHeaders, 
                id: str, 
                properties: Optional[dict[str, Any]] = None, 
                *, 
                _client_context: Optional[CosmosClientContext[CosmosBackend]] = ..., 
                _inference_client: Optional[InferenceClient[TokenCredential, _InferenceService]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[False] = False, 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[True], 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[False] = False, 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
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
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                offer_throughput: Optional[Union[int, ThroughputProperties]] = ..., 
                return_properties: Literal[True], 
                unique_key_policy: Optional[dict[str, Any]] = ..., 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @trace_operation(binding_operation='delete_container')
        def delete_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                response_hook: Callable[[Mapping[str, str], None], None] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> None: ...

        def get_container_client(self, container: Union[str, ContainerProxy, Mapping[str, Any]]) -> ContainerProxy: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_database', 'get_throughput'), ('get_throughput', ))))
        def get_throughput(
                self, 
                *, 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...

        @distributed_trace
        def list_containers(
                self, 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], ItemPaged[dict[str, Any]]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[dict[str, Any]]: ...

        @distributed_trace
        def query_containers(
                self, 
                query: Optional[Union[str, dict[str, Any]]], 
                *, 
                initial_headers: Optional[dict[str, str]] = ..., 
                max_item_count: Optional[int] = ..., 
                parameters: Optional[list[dict[str, Any]]] = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Optional[Callable[[Mapping[str, Any], ItemPaged[Any]], None]] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> ItemPaged[Any]: ...

        @trace_operation(binding_operation='read_database')
        def read(
                self, 
                *, 
                etag: Optional[str] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                match_condition: MatchConditions = ..., 
                read_consistency_strategy: Optional[str] = ..., 
                response_hook: Callable[[Mapping[str, Any], Optional[dict[str, Any]]], None] = ..., 
                timeout: Optional[float] = ..., 
                **kwargs: Any
            ) -> CosmosDict: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                return_properties: Literal[False] = False, 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> ContainerProxy: ...

        @overload
        def replace_container(
                self, 
                container: Union[str, ContainerProxy, Mapping[str, Any]], 
                partition_key: PartitionKey, 
                *, 
                analytical_storage_ttl: Optional[int] = ..., 
                computed_properties: Optional[list[dict[str, str]]] = ..., 
                conflict_resolution_policy: Optional[dict[str, Any]] = ..., 
                default_ttl: Optional[int] = ..., 
                full_text_policy: Optional[dict[str, Any]] = ..., 
                global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = ..., 
                indexing_policy: Optional[dict[str, Any]] = ..., 
                initial_headers: Optional[dict[str, str]] = ..., 
                return_properties: Literal[True], 
                vector_embedding_policy: Optional[dict[str, Any]] = ..., 
                **kwargs: Any
            ) -> tuple[ContainerProxy, CosmosDict]: ...

        @trace_operation(binding_operation=BindingAlternatives((('read_database', 'get_throughput', 'replace_throughput'), ('get_throughput', 'replace_throughput'))))
        def replace_throughput(
                self, 
                throughput: Union[int, ThroughputProperties], 
                *, 
                response_hook: Optional[Callable] = ..., 
                **kwargs: Any
            ) -> ThroughputProperties: ...


namespace azure.cosmos.documents

    class azure.cosmos.documents.ConnectionMode:
        Gateway: int = 0


    class azure.cosmos.documents.ConnectionPolicy:
        ConnectionMode: ConnectionMode
        ConnectionRetryConfiguration: Union[int, ConnectionRetryPolicy]
        EnableEndpointDiscovery: bool = True
        ExcludedLocations: list[str]
        PreferredLocations: list[str]
        RequestTimeout: int
        ResponsePayloadOnWriteDisabled: boolean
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


    class azure.cosmos.documents.DatabaseAccount:
        property ReadableLocations: list[dict[str, str]]    # Read-only
        property WritableLocations: list[dict[str, str]]    # Read-only
        ConsistencyPolicy: dict[str, Any]
        CurrentMediaStorageUsageInMB: int
        DatabaseLink: str
        EnableMultipleWritableLocations: boolean
        MaxMediaStorageUsageInMB: int
        MediaLink: str

        def __init__(self) -> None: ...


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

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.errors.CosmosBatchOperationError(HttpResponseError):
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


    class azure.cosmos.errors.CosmosClientTimeoutError(AzureError):

        def __init__(
                self, 
                message = None, 
                **kwargs
            ): ...


    class azure.cosmos.errors.CosmosHttpResponseError(HttpResponseError):

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.errors.CosmosResourceExistsError(ResourceExistsError, CosmosHttpResponseError):

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.errors.CosmosResourceNotFoundError(ResourceNotFoundError, CosmosHttpResponseError):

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

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.exceptions.CosmosBatchOperationError(HttpResponseError):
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


    class azure.cosmos.exceptions.CosmosClientTimeoutError(AzureError):

        def __init__(
                self, 
                message = None, 
                **kwargs
            ): ...


    class azure.cosmos.exceptions.CosmosHttpResponseError(HttpResponseError):

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.exceptions.CosmosResourceExistsError(ResourceExistsError, CosmosHttpResponseError):

        def __init__(
                self, 
                status_code: int = None, 
                message: str = None, 
                response = None, 
                **kwargs
            ): ...

        def __str__(self): ...


    class azure.cosmos.exceptions.CosmosResourceNotFoundError(ResourceNotFoundError, CosmosHttpResponseError):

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

    class azure.cosmos.offer.Offer:

        def __init__(
                self, 
                *args, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ..., 
                offer_throughput: Optional[int] = ..., 
                **kwargs
            ) -> None: ...

        def get_response_headers(self) -> Mapping[str, Any]: ...


    class azure.cosmos.offer.ThroughputProperties:

        def __init__(
                self, 
                *args, 
                *, 
                auto_scale_increment_percent: Optional[int] = ..., 
                auto_scale_max_throughput: Optional[int] = ..., 
                offer_throughput: Optional[int] = ..., 
                **kwargs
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