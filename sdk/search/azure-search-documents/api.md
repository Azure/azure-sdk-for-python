```py
namespace azure.search.documents

    class azure.search.documents.ApiVersion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        V2020_06_30 = "2020-06-30"
        V2023_11_01 = "2023-11-01"
        V2024_07_01 = "2024-07-01"
        V2025_09_01 = "2025-09-01"
        V2026_04_01 = "2026-04-01"
        V2026_08_01_PREVIEW = "2026-08-01-preview"
        V2026_10_01 = "2026-10-01"
        V2026_11_01_PREVIEW = "2026-11-01-preview"


    class azure.search.documents.IndexDocumentsBatch(MutableMapping[str, Any]):
        property actions: List[IndexAction]

        def __init__(
                self, 
                *, 
                actions: Optional[List[IndexAction]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        def add_delete_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def add_merge_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def add_merge_or_upload_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def add_upload_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def dequeue_actions(self, **kwargs: Any) -> List[IndexAction]: ...

        def enqueue_actions(
                self, 
                new_actions: Union[IndexAction, List[IndexAction]], 
                **kwargs: Any
            ) -> None: ...


    class azure.search.documents.RequestEntityTooLargeError(HttpResponseError):


    class azure.search.documents.SearchClient(_SearchClient): implements ContextManager 

        def __init__(
                self, 
                endpoint: str, 
                index_name: str, 
                credential: Union[AzureKeyCredential, TokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def autocomplete(
                self, 
                search_text: str, 
                suggester_name: str, 
                *, 
                filter: Optional[str] = ..., 
                highlight_post_tag: Optional[str] = ..., 
                highlight_pre_tag: Optional[str] = ..., 
                minimum_coverage: Optional[float] = ..., 
                mode: Optional[Union[str, AutocompleteMode]] = ..., 
                search_fields: Optional[list[str]] = ..., 
                top: Optional[int] = ..., 
                use_fuzzy_matching: Optional[bool] = ..., 
                **kwargs: Any
            ) -> List[AutocompleteItem]: ...

        def close(self) -> None: ...

        def delete_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-05-01-preview': ['query_source_authorization', 'enable_elevated_read']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def get_document(
                self, 
                key: str, 
                *, 
                enable_elevated_read: Optional[bool] = ..., 
                query_source_authorization: Optional[str] = ..., 
                selected_fields: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> LookupDocument: ...

        @distributed_trace
        def get_document_count(self, **kwargs: Any) -> int: ...

        @overload
        def graph(
                self, 
                *, 
                content_type: str = "application/json", 
                enable_elevated_read: Optional[bool] = ..., 
                execution_mode: Optional[Union[str, GraphQueryExecutionMode]] = ..., 
                explain: Optional[list[Union[str, GraphQueryExplainStage]]] = ..., 
                filter: Optional[str] = ..., 
                gql: str, 
                include_diagnostics: Optional[bool] = ..., 
                include_statistics: Optional[bool] = ..., 
                provenance: Optional[GraphQueryProvenanceParameters] = ..., 
                query_source_authorization: Optional[str] = ..., 
                search: Optional[str] = ..., 
                vector_queries: Optional[list[VectorQuery]] = ..., 
                **kwargs: Any
            ) -> GraphQueryResult: ...

        @overload
        def graph(
                self, 
                body: GraphRequest, 
                *, 
                content_type: str = "application/json", 
                enable_elevated_read: Optional[bool] = ..., 
                query_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> GraphQueryResult: ...

        @overload
        def graph(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                enable_elevated_read: Optional[bool] = ..., 
                query_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> GraphQueryResult: ...

        @distributed_trace
        def index_documents(
                self, 
                batch: Union[IndexDocumentsBatch, IndexDocumentsBatch, Mapping[str, Any]], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        def merge_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        def merge_or_upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        @distributed_trace
        def search(
                self, 
                search_text: Optional[str] = None, 
                *, 
                agentic_options: Optional[AgenticSearchOptions] = ..., 
                debug: Optional[Union[str, QueryDebugMode]] = ..., 
                enable_elevated_read: Optional[bool] = ..., 
                facets: Optional[List[str]] = ..., 
                filter: Optional[str] = ..., 
                highlight_fields: Optional[str] = ..., 
                highlight_post_tag: Optional[str] = ..., 
                highlight_pre_tag: Optional[str] = ..., 
                hybrid_search: Optional[HybridSearch] = ..., 
                include_total_count: Optional[bool] = ..., 
                minimum_coverage: Optional[float] = ..., 
                more_like_this: Optional[str] = ..., 
                order_by: Optional[List[str]] = ..., 
                query_answer: Optional[Union[str, QueryAnswerType]] = ..., 
                query_answer_count: Optional[int] = ..., 
                query_answer_threshold: Optional[float] = ..., 
                query_caption: Optional[Union[str, QueryCaptionType]] = ..., 
                query_caption_highlight_enabled: Optional[bool] = ..., 
                query_language: Optional[Union[str, QueryLanguage]] = ..., 
                query_rewrites: Optional[Union[str, QueryRewritesType]] = ..., 
                query_source_authorization: Optional[str] = ..., 
                query_type: Optional[Union[str, QueryType]] = ..., 
                scoring_parameters: Optional[List[str]] = ..., 
                scoring_profile: Optional[str] = ..., 
                scoring_statistics: Optional[Union[str, ScoringStatistics]] = ..., 
                search_fields: Optional[List[str]] = ..., 
                search_mode: Optional[Union[str, SearchMode]] = ..., 
                select: Optional[List[str]] = ..., 
                semantic_configuration_name: Optional[str] = ..., 
                semantic_error_mode: Optional[Union[str, SemanticErrorMode]] = ..., 
                semantic_fields: Optional[List[str]] = ..., 
                semantic_max_wait_in_milliseconds: Optional[int] = ..., 
                semantic_query: Optional[str] = ..., 
                session_id: Optional[str] = ..., 
                skip: Optional[int] = ..., 
                speller: Optional[Union[str, QuerySpellerType]] = ..., 
                top: Optional[int] = ..., 
                vector_filter_mode: Optional[Union[str, VectorFilterMode]] = ..., 
                vector_queries: Optional[Sequence[Union[VectorQuery, VectorQuery]]] = ..., 
                **kwargs: Any
            ) -> SearchItemPaged[Dict]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...

        @distributed_trace
        def suggest(
                self, 
                search_text: str, 
                suggester_name: str, 
                *, 
                filter: Optional[str] = ..., 
                highlight_post_tag: Optional[str] = ..., 
                highlight_pre_tag: Optional[str] = ..., 
                minimum_coverage: Optional[float] = ..., 
                order_by: Optional[List[str]] = ..., 
                search_fields: Optional[List[str]] = ..., 
                select: Optional[List[str]] = ..., 
                top: Optional[int] = ..., 
                use_fuzzy_matching: Optional[bool] = ..., 
                **kwargs: Any
            ) -> List[SuggestResult]: ...

        def upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...


    class azure.search.documents.SearchIndexingBufferedSender: implements ContextManager 
        property actions: List[IndexAction]    # Read-only

        def __init__(
                self, 
                endpoint: str, 
                index_name: str, 
                credential: Union[AzureKeyCredential, TokenCredential], 
                *, 
                api_version: Optional[str] = ..., 
                audience: Optional[str] = ..., 
                auto_flush: Optional[bool] = ..., 
                auto_flush_interval: Optional[int] = ..., 
                initial_batch_action_count: Optional[int] = ..., 
                max_retries_per_action: Optional[int] = ..., 
                on_error: Optional[callable] = ..., 
                on_new: Optional[callable] = ..., 
                on_progress: Optional[callable] = ..., 
                on_remove: Optional[callable] = ..., 
                **kwargs: Any
            ) -> None: ...

        def __repr__(self) -> str: ...

        @distributed_trace
        def close(self, **kwargs) -> None: ...

        @distributed_trace
        def delete_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def flush(
                self, 
                timeout: int = 86400, 
                **kwargs: Any
            ) -> bool: ...

        @distributed_trace
        def index_documents(
                self, 
                batch: Union[IndexDocumentsBatch, IndexDocumentsBatch, Mapping[str, Any]], 
                **kwargs
            ) -> List[IndexingResult]: ...

        @distributed_trace
        def merge_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def merge_or_upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...


    class azure.search.documents.SearchItemPaged(ItemPaged[ReturnType]):

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        def __next__(self) -> ReturnType: ...

        def get_answers(self) -> Optional[List[QueryAnswerResult]]: ...

        def get_count(self) -> int: ...

        def get_coverage(self) -> float: ...

        def get_debug_info(self) -> Optional[DebugInfo]: ...

        def get_facets(self) -> Optional[Dict]: ...


namespace azure.search.documents.aio

    class azure.search.documents.aio.AsyncSearchItemPaged(AsyncItemPaged[ReturnType]):

        async def __anext__(self) -> ReturnType: ...

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        async def get_answers(self) -> Optional[List[QueryAnswerResult]]: ...

        async def get_count(self) -> int: ...

        async def get_coverage(self) -> float: ...

        async def get_debug_info(self) -> Optional[DebugInfo]: ...

        async def get_facets(self) -> Optional[Dict]: ...


    class azure.search.documents.aio.SearchClient(_SearchClient): implements AsyncContextManager 

        def __init__(
                self, 
                endpoint: str, 
                index_name: str, 
                credential: Union[AzureKeyCredential, AsyncTokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def autocomplete(
                self, 
                search_text: str, 
                suggester_name: str, 
                *, 
                filter: Optional[str] = ..., 
                highlight_post_tag: Optional[str] = ..., 
                highlight_pre_tag: Optional[str] = ..., 
                minimum_coverage: Optional[float] = ..., 
                mode: Optional[Union[str, AutocompleteMode]] = ..., 
                search_fields: Optional[list[str]] = ..., 
                top: Optional[int] = ..., 
                use_fuzzy_matching: Optional[bool] = ..., 
                **kwargs: Any
            ) -> List[AutocompleteItem]: ...

        async def close(self) -> None: ...

        async def delete_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        @distributed_trace_async
        @api_version_validation(params_added_on={'2026-05-01-preview': ['query_source_authorization', 'enable_elevated_read']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        async def get_document(
                self, 
                key: str, 
                *, 
                enable_elevated_read: Optional[bool] = ..., 
                query_source_authorization: Optional[str] = ..., 
                selected_fields: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> LookupDocument: ...

        @distributed_trace_async
        async def get_document_count(self, **kwargs: Any) -> int: ...

        @overload
        async def graph(
                self, 
                *, 
                content_type: str = "application/json", 
                enable_elevated_read: Optional[bool] = ..., 
                execution_mode: Optional[Union[str, GraphQueryExecutionMode]] = ..., 
                explain: Optional[list[Union[str, GraphQueryExplainStage]]] = ..., 
                filter: Optional[str] = ..., 
                gql: str, 
                include_diagnostics: Optional[bool] = ..., 
                include_statistics: Optional[bool] = ..., 
                provenance: Optional[GraphQueryProvenanceParameters] = ..., 
                query_source_authorization: Optional[str] = ..., 
                search: Optional[str] = ..., 
                vector_queries: Optional[list[VectorQuery]] = ..., 
                **kwargs: Any
            ) -> GraphQueryResult: ...

        @overload
        async def graph(
                self, 
                body: GraphRequest, 
                *, 
                content_type: str = "application/json", 
                enable_elevated_read: Optional[bool] = ..., 
                query_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> GraphQueryResult: ...

        @overload
        async def graph(
                self, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                enable_elevated_read: Optional[bool] = ..., 
                query_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> GraphQueryResult: ...

        @distributed_trace_async
        async def index_documents(
                self, 
                batch: Union[IndexDocumentsBatch, IndexDocumentsBatch, Mapping[str, Any]], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        async def merge_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        async def merge_or_upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...

        @distributed_trace_async
        async def search(
                self, 
                search_text: Optional[str] = None, 
                *, 
                agentic_options: Optional[AgenticSearchOptions] = ..., 
                debug: Optional[Union[str, QueryDebugMode]] = ..., 
                enable_elevated_read: Optional[bool] = ..., 
                facets: Optional[List[str]] = ..., 
                filter: Optional[str] = ..., 
                highlight_fields: Optional[str] = ..., 
                highlight_post_tag: Optional[str] = ..., 
                highlight_pre_tag: Optional[str] = ..., 
                hybrid_search: Optional[HybridSearch] = ..., 
                include_total_count: Optional[bool] = ..., 
                minimum_coverage: Optional[float] = ..., 
                more_like_this: Optional[str] = ..., 
                order_by: Optional[List[str]] = ..., 
                query_answer: Optional[Union[str, QueryAnswerType]] = ..., 
                query_answer_count: Optional[int] = ..., 
                query_answer_threshold: Optional[float] = ..., 
                query_caption: Optional[Union[str, QueryCaptionType]] = ..., 
                query_caption_highlight_enabled: Optional[bool] = ..., 
                query_language: Optional[Union[str, QueryLanguage]] = ..., 
                query_rewrites: Optional[Union[str, QueryRewritesType]] = ..., 
                query_source_authorization: Optional[str] = ..., 
                query_type: Optional[Union[str, QueryType]] = ..., 
                scoring_parameters: Optional[List[str]] = ..., 
                scoring_profile: Optional[str] = ..., 
                scoring_statistics: Optional[Union[str, ScoringStatistics]] = ..., 
                search_fields: Optional[List[str]] = ..., 
                search_mode: Optional[Union[str, SearchMode]] = ..., 
                select: Optional[List[str]] = ..., 
                semantic_configuration_name: Optional[str] = ..., 
                semantic_error_mode: Optional[Union[str, SemanticErrorMode]] = ..., 
                semantic_fields: Optional[List[str]] = ..., 
                semantic_max_wait_in_milliseconds: Optional[int] = ..., 
                semantic_query: Optional[str] = ..., 
                session_id: Optional[str] = ..., 
                skip: Optional[int] = ..., 
                speller: Optional[Union[str, QuerySpellerType]] = ..., 
                top: Optional[int] = ..., 
                vector_filter_mode: Optional[Union[str, VectorFilterMode]] = ..., 
                vector_queries: Optional[Sequence[Union[VectorQuery, VectorQuery]]] = ..., 
                **kwargs: Any
            ) -> AsyncSearchItemPaged[Dict]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...

        @distributed_trace_async
        async def suggest(
                self, 
                search_text: str, 
                suggester_name: str, 
                *, 
                filter: Optional[str] = ..., 
                highlight_post_tag: Optional[str] = ..., 
                highlight_pre_tag: Optional[str] = ..., 
                minimum_coverage: Optional[float] = ..., 
                order_by: Optional[List[str]] = ..., 
                search_fields: Optional[List[str]] = ..., 
                select: Optional[List[str]] = ..., 
                top: Optional[int] = ..., 
                use_fuzzy_matching: Optional[bool] = ..., 
                **kwargs: Any
            ) -> List[SuggestResult]: ...

        async def upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs: Any
            ) -> List[IndexingResult]: ...


    class azure.search.documents.aio.SearchIndexingBufferedSender: implements AsyncContextManager 
        property actions: List[IndexAction]    # Read-only

        def __init__(
                self, 
                endpoint: str, 
                index_name: str, 
                credential: Union[AzureKeyCredential, AsyncTokenCredential], 
                *, 
                api_version: Optional[str] = ..., 
                audience: Optional[str] = ..., 
                auto_flush: Optional[bool] = ..., 
                auto_flush_interval: Optional[int] = ..., 
                initial_batch_action_count: Optional[int] = ..., 
                max_retries_per_action: Optional[int] = ..., 
                on_error: Optional[callable] = ..., 
                on_new: Optional[callable] = ..., 
                on_progress: Optional[callable] = ..., 
                on_remove: Optional[callable] = ..., 
                **kwargs: Any
            ) -> None: ...

        def __repr__(self) -> str: ...

        @distributed_trace_async
        async def close(self, **kwargs) -> None: ...

        @distributed_trace_async
        async def delete_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def flush(
                self, 
                timeout: int = 86400, 
                **kwargs: Any
            ) -> bool: ...

        @distributed_trace_async
        async def index_documents(
                self, 
                batch: Union[IndexDocumentsBatch, IndexDocumentsBatch, Mapping[str, Any]], 
                **kwargs
            ) -> List[IndexingResult]: ...

        @distributed_trace_async
        async def merge_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def merge_or_upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def upload_documents(
                self, 
                documents: List[Dict], 
                **kwargs
            ) -> None: ...


namespace azure.search.documents.indexes

    class azure.search.documents.indexes.SearchIndexClient(_SearchIndexClient): implements ContextManager 

        def __init__(
                self, 
                endpoint: str, 
                credential: Union[AzureKeyCredential, TokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def analyze_text(
                self, 
                index_name: str, 
                analyze_request: Union[AnalyzeTextOptions, AnalyzeTextOptions, IO[bytes]], 
                **kwargs: Any
            ) -> AnalyzeResult: ...

        @overload
        def begin_ingest_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> LROPoller[KnowledgeSourceFile]: ...

        @overload
        def begin_ingest_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> LROPoller[KnowledgeSourceFile]: ...

        @overload
        def begin_ingest_knowledge_source_file_replacement(
                self, 
                name: str, 
                file_id: str, 
                body: UpdateKnowledgeSourceFileRequest, 
                **kwargs: Any
            ) -> LROPoller[KnowledgeSourceFile]: ...

        @overload
        def begin_ingest_knowledge_source_file_replacement(
                self, 
                name: str, 
                file_id: str, 
                body: UpdateKnowledgeSourceFileRequest, 
                **kwargs: Any
            ) -> LROPoller[KnowledgeSourceFile]: ...

        def close(self) -> None: ...

        @overload
        def create_alias(
                self, 
                alias: SearchAlias, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchAlias: ...

        @overload
        def create_alias(
                self, 
                alias: SearchAlias, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchAlias: ...

        @overload
        def create_alias(
                self, 
                alias: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchAlias: ...

        @overload
        def create_index(
                self, 
                index: SearchIndex, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndex: ...

        @overload
        def create_index(
                self, 
                index: Union[SearchIndex, SearchIndexInput], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndex: ...

        @overload
        def create_index(
                self, 
                index: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndex: ...

        @overload
        def create_knowledge_base(
                self, 
                knowledge_base: KnowledgeBase, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @overload
        def create_knowledge_base(
                self, 
                knowledge_base: Union[KnowledgeBase, KnowledgeBaseInput], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @overload
        def create_knowledge_base(
                self, 
                knowledge_base: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @overload
        def create_knowledge_source(
                self, 
                knowledge_source: KnowledgeSource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @overload
        def create_knowledge_source(
                self, 
                knowledge_source: KnowledgeSource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @overload
        def create_knowledge_source(
                self, 
                knowledge_source: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @distributed_trace
        def create_or_update_alias(
                self, 
                alias: Union[SearchAlias, SearchAlias, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> SearchAlias: ...

        @distributed_trace
        def create_or_update_index(
                self, 
                index: Union[SearchIndex, SearchIndex, SearchIndexInput, JSON], 
                allow_index_downtime: Optional[bool] = None, 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> SearchIndex: ...

        @distributed_trace
        def create_or_update_knowledge_base(
                self, 
                knowledge_base: Union[KnowledgeBase, KnowledgeBase, KnowledgeBaseInput, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @distributed_trace
        def create_or_update_knowledge_source(
                self, 
                knowledge_source: Union[KnowledgeSource, KnowledgeSource, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @distributed_trace
        def create_or_update_synonym_map(
                self, 
                synonym_map: Union[SynonymMap, SynonymMap, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> SynonymMap: ...

        @overload
        def create_synonym_map(
                self, 
                synonym_map: SynonymMap, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SynonymMap: ...

        @overload
        def create_synonym_map(
                self, 
                synonym_map: SynonymMap, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SynonymMap: ...

        @overload
        def create_synonym_map(
                self, 
                synonym_map: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SynonymMap: ...

        @distributed_trace
        def delete_alias(
                self, 
                alias: Union[str, SearchAlias], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_index(
                self, 
                index: Union[str, SearchIndex], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_knowledge_base(
                self, 
                knowledge_base: Union[str, KnowledgeBase], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_knowledge_source(
                self, 
                knowledge_source: Union[str, KnowledgeSource], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_knowledge_source_file(
                self, 
                name: str, 
                file_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_synonym_map(
                self, 
                synonym_map: Union[str, SynonymMap], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get_alias(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchAlias: ...

        @distributed_trace
        def get_index(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndex: ...

        @distributed_trace
        def get_index_statistics(
                self, 
                index_name: str, 
                **kwargs: Any
            ) -> GetIndexStatisticsResult: ...

        @distributed_trace
        def get_knowledge_base(
                self, 
                name: str, 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @distributed_trace
        def get_knowledge_source(
                self, 
                name: str, 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'client_request_id', 'name', 'accept', 'operation_id']}, api_versions_list=['2026-11-01-preview'])
        def get_knowledge_source_file_ingestion_operation(
                self, 
                name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> KnowledgeSourceFileIngestionOperation: ...

        @distributed_trace
        def get_knowledge_source_status(
                self, 
                name: str, 
                **kwargs: Any
            ) -> KnowledgeSourceStatus: ...

        def get_search_client(
                self, 
                index_name: str, 
                **kwargs: Any
            ) -> SearchClient: ...

        @distributed_trace
        def get_service_statistics(self, **kwargs: Any) -> SearchServiceStatistics: ...

        @distributed_trace
        def get_synonym_map(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SynonymMap: ...

        @distributed_trace
        def get_synonym_map_names(self, **kwargs: Any) -> List[str]: ...

        @distributed_trace
        def get_synonym_maps(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SynonymMap]: ...

        @distributed_trace
        def list_alias_names(self, **kwargs: Any) -> ItemPaged[str]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_aliases(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SearchAlias]: ...

        @distributed_trace
        def list_index_names(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[str]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-08-01-preview', params_added_on={'2026-08-01-preview': ['api_version', 'client_request_id', 'accept', 'search', 'page_size', 'search_type']}, api_versions_list=['2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_index_stats_summary(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[IndexStatisticsSummary]: ...

        @distributed_trace
        def list_indexes(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SearchIndex]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_knowledge_bases(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[KnowledgeBase]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'client_request_id', 'name', 'accept', 'page_size', 'continuation_token_parameter']}, api_versions_list=['2026-11-01-preview'])
        def list_knowledge_source_file_ingestion_operations(
                self, 
                name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[KnowledgeSourceFileIngestionOperation]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-05-01-preview', params_added_on={'2026-05-01-preview': ['api_version', 'client_request_id', 'name', 'accept'], '2026-08-01-preview': ['prefix', 'search', 'page_size', 'search_type']}, api_versions_list=['2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_knowledge_source_files(
                self, 
                name: str, 
                *, 
                page_size: Optional[int] = ..., 
                prefix: Optional[str] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[KnowledgeSourceFile]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_knowledge_sources(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[KnowledgeSource]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_synonym_maps(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SynonymMap]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...

        @distributed_trace
        def update_knowledge_source_file(
                self, 
                name: str, 
                file_id: str, 
                body: Union[UpdateKnowledgeSourceFileRequest, UpdateKnowledgeSourceFileRequest], 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...

        @distributed_trace
        def upload_knowledge_source_file(
                self, 
                name: str, 
                file: Union[bytes, IO[bytes]], 
                *, 
                content_disposition: Optional[str] = ..., 
                filename: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...

        @overload
        def upload_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...

        @overload
        def upload_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...


    class azure.search.documents.indexes.SearchIndexerClient(_SearchIndexerClient): implements ContextManager 

        def __init__(
                self, 
                endpoint: str, 
                credential: Union[AzureKeyCredential, TokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        def close(self) -> None: ...

        @overload
        def create_data_source_connection(
                self, 
                data_source_connection: SearchIndexerDataSourceConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @overload
        def create_data_source_connection(
                self, 
                data_source_connection: SearchIndexerDataSourceConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @overload
        def create_data_source_connection(
                self, 
                data_source_connection: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @overload
        def create_indexer(
                self, 
                indexer: SearchIndexer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @overload
        def create_indexer(
                self, 
                indexer: SearchIndexer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @overload
        def create_indexer(
                self, 
                indexer: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @distributed_trace
        def create_or_update_data_source_connection(
                self, 
                data_source_connection: Union[SearchIndexerDataSourceConnection, SearchIndexerDataSourceConnection, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                skip_indexer_reset_requirement_for_cache: Optional[bool] = ..., 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @distributed_trace
        def create_or_update_indexer(
                self, 
                indexer: Union[SearchIndexer, SearchIndexer, JSON], 
                *, 
                disable_cache_reprocessing_change_detection: Optional[bool] = ..., 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                skip_indexer_reset_requirement_for_cache: Optional[bool] = ..., 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @distributed_trace
        def create_or_update_skillset(
                self, 
                skillset: Union[SearchIndexerSkillset, SearchIndexerSkillset, JSON], 
                *, 
                disable_cache_reprocessing_change_detection: Optional[bool] = ..., 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                skip_indexer_reset_requirement_for_cache: Optional[bool] = ..., 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @overload
        def create_skillset(
                self, 
                skillset: SearchIndexerSkillset, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @overload
        def create_skillset(
                self, 
                skillset: SearchIndexerSkillset, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @overload
        def create_skillset(
                self, 
                skillset: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @distributed_trace
        def delete_data_source_connection(
                self, 
                data_source_connection: Union[str, SearchIndexerDataSourceConnection], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_indexer(
                self, 
                indexer: Union[str, SearchIndexer], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def delete_skillset(
                self, 
                skillset: Union[str, SearchIndexerSkillset], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get_data_source_connection(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @distributed_trace
        def get_data_source_connection_names(self, **kwargs: Any) -> Sequence[str]: ...

        @distributed_trace
        def get_data_source_connections(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SearchIndexerDataSourceConnection]: ...

        @distributed_trace
        def get_indexer(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @distributed_trace
        def get_indexer_names(self, **kwargs: Any) -> Sequence[str]: ...

        @distributed_trace
        def get_indexer_status(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexerStatus: ...

        @distributed_trace
        def get_indexers(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SearchIndexer]: ...

        @distributed_trace
        def get_skillset(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @distributed_trace
        def get_skillset_names(self, **kwargs: Any) -> List[str]: ...

        @distributed_trace
        def get_skillsets(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SearchIndexerSkillset]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_data_source_connections(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SearchIndexerDataSourceConnection]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_indexers(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SearchIndexer]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_skillsets(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SearchIndexerSkillset]: ...

        @distributed_trace
        def reset_documents(
                self, 
                name: str, 
                keys_or_ids: Optional[Union[DocumentKeysOrIds, JSON, IO[bytes]]] = None, 
                *, 
                overwrite: Optional[bool] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def reset_indexer(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def reset_skills(
                self, 
                name: str, 
                skill_names: Union[SkillNames, JSON, IO[bytes]], 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def resync(
                self, 
                name: str, 
                indexer_resync: Union[IndexerResyncBody, IndexerResyncBody, JSON, IO[bytes]], 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def run_indexer(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...


namespace azure.search.documents.indexes.aio

    class azure.search.documents.indexes.aio.SearchIndexClient(_SearchIndexClient): implements AsyncContextManager 

        def __init__(
                self, 
                endpoint: str, 
                credential: Union[AzureKeyCredential, AsyncTokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def analyze_text(
                self, 
                index_name: str, 
                analyze_request: Union[AnalyzeTextOptions, AnalyzeTextOptions, IO[bytes]], 
                **kwargs: Any
            ) -> AnalyzeResult: ...

        @overload
        async def begin_ingest_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> AsyncLROPoller[KnowledgeSourceFile]: ...

        @overload
        async def begin_ingest_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> AsyncLROPoller[KnowledgeSourceFile]: ...

        @overload
        async def begin_ingest_knowledge_source_file_replacement(
                self, 
                name: str, 
                file_id: str, 
                body: UpdateKnowledgeSourceFileRequest, 
                **kwargs: Any
            ) -> AsyncLROPoller[KnowledgeSourceFile]: ...

        @overload
        async def begin_ingest_knowledge_source_file_replacement(
                self, 
                name: str, 
                file_id: str, 
                body: UpdateKnowledgeSourceFileRequest, 
                **kwargs: Any
            ) -> AsyncLROPoller[KnowledgeSourceFile]: ...

        async def close(self) -> None: ...

        @overload
        async def create_alias(
                self, 
                alias: SearchAlias, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchAlias: ...

        @overload
        async def create_alias(
                self, 
                alias: SearchAlias, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchAlias: ...

        @overload
        async def create_alias(
                self, 
                alias: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchAlias: ...

        @overload
        async def create_index(
                self, 
                index: SearchIndex, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndex: ...

        @overload
        async def create_index(
                self, 
                index: Union[SearchIndex, SearchIndexInput], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndex: ...

        @overload
        async def create_index(
                self, 
                index: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndex: ...

        @overload
        async def create_knowledge_base(
                self, 
                knowledge_base: KnowledgeBase, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @overload
        async def create_knowledge_base(
                self, 
                knowledge_base: Union[KnowledgeBase, KnowledgeBaseInput], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @overload
        async def create_knowledge_base(
                self, 
                knowledge_base: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @overload
        async def create_knowledge_source(
                self, 
                knowledge_source: KnowledgeSource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @overload
        async def create_knowledge_source(
                self, 
                knowledge_source: KnowledgeSource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @overload
        async def create_knowledge_source(
                self, 
                knowledge_source: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @distributed_trace_async
        async def create_or_update_alias(
                self, 
                alias: Union[SearchAlias, SearchAlias, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> SearchAlias: ...

        @distributed_trace_async
        async def create_or_update_index(
                self, 
                index: Union[SearchIndex, SearchIndex, SearchIndexInput, JSON], 
                allow_index_downtime: Optional[bool] = None, 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> SearchIndex: ...

        @distributed_trace_async
        async def create_or_update_knowledge_base(
                self, 
                knowledge_base: Union[KnowledgeBase, KnowledgeBase, KnowledgeBaseInput, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @distributed_trace_async
        async def create_or_update_knowledge_source(
                self, 
                knowledge_source: Union[KnowledgeSource, KnowledgeSource, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @distributed_trace_async
        async def create_or_update_synonym_map(
                self, 
                synonym_map: Union[SynonymMap, SynonymMap, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> SynonymMap: ...

        @overload
        async def create_synonym_map(
                self, 
                synonym_map: SynonymMap, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SynonymMap: ...

        @overload
        async def create_synonym_map(
                self, 
                synonym_map: SynonymMap, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SynonymMap: ...

        @overload
        async def create_synonym_map(
                self, 
                synonym_map: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SynonymMap: ...

        @distributed_trace_async
        async def delete_alias(
                self, 
                alias: Union[str, SearchAlias], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_index(
                self, 
                index: Union[str, SearchIndex], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_knowledge_base(
                self, 
                knowledge_base: Union[str, KnowledgeBase], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_knowledge_source(
                self, 
                knowledge_source: Union[str, KnowledgeSource], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_knowledge_source_file(
                self, 
                name: str, 
                file_id: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_synonym_map(
                self, 
                synonym_map: Union[str, SynonymMap], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get_alias(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchAlias: ...

        @distributed_trace_async
        async def get_index(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndex: ...

        @distributed_trace_async
        async def get_index_statistics(
                self, 
                index_name: str, 
                **kwargs: Any
            ) -> GetIndexStatisticsResult: ...

        @distributed_trace_async
        async def get_knowledge_base(
                self, 
                name: str, 
                **kwargs: Any
            ) -> KnowledgeBase: ...

        @distributed_trace_async
        async def get_knowledge_source(
                self, 
                name: str, 
                **kwargs: Any
            ) -> KnowledgeSource: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'client_request_id', 'name', 'accept', 'operation_id']}, api_versions_list=['2026-11-01-preview'])
        async def get_knowledge_source_file_ingestion_operation(
                self, 
                name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> KnowledgeSourceFileIngestionOperation: ...

        @distributed_trace_async
        async def get_knowledge_source_status(
                self, 
                name: str, 
                **kwargs: Any
            ) -> KnowledgeSourceStatus: ...

        def get_search_client(
                self, 
                index_name: str, 
                **kwargs: Any
            ) -> SearchClient: ...

        @distributed_trace_async
        async def get_service_statistics(self, **kwargs: Any) -> SearchServiceStatistics: ...

        @distributed_trace_async
        async def get_synonym_map(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SynonymMap: ...

        @distributed_trace_async
        async def get_synonym_map_names(self, **kwargs: Any) -> List[str]: ...

        @distributed_trace_async
        async def get_synonym_maps(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SynonymMap]: ...

        @distributed_trace
        def list_alias_names(self, **kwargs) -> AsyncItemPaged[str]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_aliases(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SearchAlias]: ...

        @distributed_trace
        def list_index_names(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[str]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-08-01-preview', params_added_on={'2026-08-01-preview': ['api_version', 'client_request_id', 'accept', 'search', 'page_size', 'search_type']}, api_versions_list=['2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_index_stats_summary(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[IndexStatisticsSummary]: ...

        @distributed_trace
        def list_indexes(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SearchIndex]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_knowledge_bases(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[KnowledgeBase]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-11-01-preview', params_added_on={'2026-11-01-preview': ['api_version', 'client_request_id', 'name', 'accept', 'page_size', 'continuation_token_parameter']}, api_versions_list=['2026-11-01-preview'])
        def list_knowledge_source_file_ingestion_operations(
                self, 
                name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[KnowledgeSourceFileIngestionOperation]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-05-01-preview', params_added_on={'2026-05-01-preview': ['api_version', 'client_request_id', 'name', 'accept'], '2026-08-01-preview': ['prefix', 'search', 'page_size', 'search_type']}, api_versions_list=['2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_knowledge_source_files(
                self, 
                name: str, 
                *, 
                page_size: Optional[int] = ..., 
                prefix: Optional[str] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[KnowledgeSourceFile]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_knowledge_sources(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[KnowledgeSource]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_synonym_maps(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SynonymMap]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...

        @distributed_trace_async
        async def update_knowledge_source_file(
                self, 
                name: str, 
                file_id: str, 
                body: Union[UpdateKnowledgeSourceFileRequest, UpdateKnowledgeSourceFileRequest], 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...

        @distributed_trace_async
        async def upload_knowledge_source_file(
                self, 
                name: str, 
                file: Union[bytes, IO[bytes]], 
                *, 
                content_disposition: Optional[str] = ..., 
                filename: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...

        @overload
        async def upload_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...

        @overload
        async def upload_knowledge_source_file_multipart(
                self, 
                name: str, 
                body: UploadKnowledgeSourceFileMultipartRequest, 
                **kwargs: Any
            ) -> KnowledgeSourceFile: ...


    class azure.search.documents.indexes.aio.SearchIndexerClient(_SearchIndexerClient): implements AsyncContextManager 

        def __init__(
                self, 
                endpoint: str, 
                credential: Union[AzureKeyCredential, AsyncTokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        async def close(self) -> None: ...

        @overload
        async def create_data_source_connection(
                self, 
                data_source_connection: SearchIndexerDataSourceConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @overload
        async def create_data_source_connection(
                self, 
                data_source_connection: SearchIndexerDataSourceConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @overload
        async def create_data_source_connection(
                self, 
                data_source_connection: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @overload
        async def create_indexer(
                self, 
                indexer: SearchIndexer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @overload
        async def create_indexer(
                self, 
                indexer: SearchIndexer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @overload
        async def create_indexer(
                self, 
                indexer: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @distributed_trace_async
        async def create_or_update_data_source_connection(
                self, 
                data_source_connection: Union[SearchIndexerDataSourceConnection, SearchIndexerDataSourceConnection, JSON], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                skip_indexer_reset_requirement_for_cache: Optional[bool] = ..., 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @distributed_trace_async
        async def create_or_update_indexer(
                self, 
                indexer: Union[SearchIndexer, SearchIndexer, JSON], 
                *, 
                disable_cache_reprocessing_change_detection: Optional[bool] = ..., 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                skip_indexer_reset_requirement_for_cache: Optional[bool] = ..., 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @distributed_trace_async
        async def create_or_update_skillset(
                self, 
                skillset: Union[SearchIndexerSkillset, SearchIndexerSkillset, JSON], 
                *, 
                disable_cache_reprocessing_change_detection: Optional[bool] = ..., 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                skip_indexer_reset_requirement_for_cache: Optional[bool] = ..., 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @overload
        async def create_skillset(
                self, 
                skillset: SearchIndexerSkillset, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @overload
        async def create_skillset(
                self, 
                skillset: SearchIndexerSkillset, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @overload
        async def create_skillset(
                self, 
                skillset: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @distributed_trace_async
        async def delete_data_source_connection(
                self, 
                data_source_connection: Union[str, SearchIndexerDataSourceConnection], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_indexer(
                self, 
                indexer: Union[str, SearchIndexer], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def delete_skillset(
                self, 
                skillset: Union[str, SearchIndexerSkillset], 
                *, 
                match_condition: MatchConditions = MatchConditions.Unconditionally, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get_data_source_connection(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexerDataSourceConnection: ...

        @distributed_trace_async
        async def get_data_source_connection_names(self, **kwargs) -> Sequence[str]: ...

        @distributed_trace_async
        async def get_data_source_connections(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SearchIndexerDataSourceConnection]: ...

        @distributed_trace_async
        async def get_indexer(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexer: ...

        @distributed_trace_async
        async def get_indexer_names(self, **kwargs) -> Sequence[str]: ...

        @distributed_trace_async
        async def get_indexer_status(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexerStatus: ...

        @distributed_trace_async
        async def get_indexers(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SearchIndexer]: ...

        @distributed_trace_async
        async def get_skillset(
                self, 
                name: str, 
                **kwargs: Any
            ) -> SearchIndexerSkillset: ...

        @distributed_trace_async
        async def get_skillset_names(self, **kwargs) -> Sequence[str]: ...

        @distributed_trace_async
        async def get_skillsets(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[List[str]] = ..., 
                **kwargs: Any
            ) -> List[SearchIndexerSkillset]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_data_source_connections(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SearchIndexerDataSourceConnection]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_indexers(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SearchIndexer]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-08-01-preview': ['search', 'page_size', 'search_type']}, api_versions_list=['2025-11-01-preview', '2026-04-01', '2026-05-01-preview', '2026-08-01-preview', '2026-10-01', '2026-11-01-preview'])
        def list_skillsets(
                self, 
                *, 
                page_size: Optional[int] = ..., 
                search: Optional[str] = ..., 
                search_type: Optional[Union[str, ListingSearchType]] = ..., 
                select: Optional[list[str]] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SearchIndexerSkillset]: ...

        @distributed_trace_async
        async def reset_documents(
                self, 
                name: str, 
                keys_or_ids: Optional[Union[DocumentKeysOrIds, JSON, IO[bytes]]] = None, 
                *, 
                overwrite: Optional[bool] = ..., 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def reset_indexer(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def reset_skills(
                self, 
                name: str, 
                skill_names: Union[SkillNames, JSON, IO[bytes]], 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def resync(
                self, 
                name: str, 
                indexer_resync: Union[IndexerResyncBody, IndexerResyncBody, JSON, IO[bytes]], 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def run_indexer(
                self, 
                name: str, 
                **kwargs: Any
            ) -> None: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...


namespace azure.search.documents.indexes.models

    def azure.search.documents.indexes.models.ComplexField(
            *, 
            collection: bool = False, 
            fields: Optional[List[SearchField]] = ..., 
            name: str, 
            **kw
        ) -> SearchField: ...


    def azure.search.documents.indexes.models.SearchableField(
            *, 
            analyzer_name: Optional[Union[str, LexicalAnalyzerName]] = ..., 
            collection: bool = False, 
            facetable: bool = False, 
            filterable: bool = False, 
            hidden: bool = False, 
            index_analyzer_name: Optional[Union[str, LexicalAnalyzerName]] = ..., 
            key: bool = False, 
            name: str, 
            search_analyzer_name: Optional[Union[str, LexicalAnalyzerName]] = ..., 
            searchable: bool = True, 
            sortable: bool = False, 
            synonym_map_names: Optional[List[str]] = ..., 
            **kw
        ) -> SearchField: ...


    def azure.search.documents.indexes.models.SimpleField(
            *, 
            facetable: bool = False, 
            filterable: bool = False, 
            hidden: bool = False, 
            key: bool = False, 
            name: str, 
            sortable: bool = False, 
            type: Union[str, SearchFieldDataType], 
            **kw
        ) -> SearchField: ...


    class azure.search.documents.indexes.models.AIFoundryModelCatalogName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COHERE_EMBED_V3_ENGLISH = "Cohere-embed-v3-english"
        COHERE_EMBED_V3_MULTILINGUAL = "Cohere-embed-v3-multilingual"
        COHERE_EMBED_V4 = "Cohere-embed-v4"
        FACEBOOK_DINO_V2_IMAGE_EMBEDDINGS_VIT_BASE = "Facebook-DinoV2-Image-Embeddings-ViT-Base"
        FACEBOOK_DINO_V2_IMAGE_EMBEDDINGS_VIT_GIANT = "Facebook-DinoV2-Image-Embeddings-ViT-Giant"
        OPEN_AI_CLIP_IMAGE_TEXT_EMBEDDINGS_VIT_BASE_PATCH32 = "OpenAI-CLIP-Image-Text-Embeddings-vit-base-patch32"
        OPEN_AI_CLIP_IMAGE_TEXT_EMBEDDINGS_VIT_LARGE_PATCH14_336 = "OpenAI-CLIP-Image-Text-Embeddings-ViT-Large-Patch14-336"


    class azure.search.documents.indexes.models.AIServicesAccountIdentity(CognitiveServicesAccount, discriminator='#Microsoft.Azure.Search.AIServicesByIdentity'):
        description: str
        identity: Optional[SearchIndexerDataIdentity]
        odata_type: Literal["#AIServicesByIdentity"]
        subdomain_url: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                identity: Optional[SearchIndexerDataIdentity] = ..., 
                subdomain_url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AIServicesAccountKey(CognitiveServicesAccount, discriminator='#Microsoft.Azure.Search.AIServicesByKey'):
        description: str
        key: str
        odata_type: Literal["#AIServicesByKey"]
        subdomain_url: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                key: str, 
                subdomain_url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AIServicesVisionParameters(_Model):
        api_key: Optional[str]
        auth_identity: Optional[SearchIndexerDataIdentity]
        model_version: str
        resource_uri: str

        @overload
        def __init__(
                self, 
                *, 
                api_key: Optional[str] = ..., 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                model_version: str, 
                resource_uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AIServicesVisionVectorizer(VectorSearchVectorizer, discriminator='aiServicesVision'):
        ai_services_vision_parameters: Optional[AIServicesVisionParameters]
        kind: Literal[VectorSearchVectorizerKind.AI_SERVICES_VISION]
        vectorizer_name: str

        @overload
        def __init__(
                self, 
                *, 
                ai_services_vision_parameters: Optional[AIServicesVisionParameters] = ..., 
                vectorizer_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AnalyzeResult(_Model):
        tokens: list[AnalyzedTokenInfo]

        @overload
        def __init__(
                self, 
                *, 
                tokens: list[AnalyzedTokenInfo]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AnalyzeTextOptions(_Model):
        analyzer_name: Optional[Union[str, LexicalAnalyzerName]]
        char_filters: Optional[list[Union[str, CharFilterName]]]
        normalizer_name: Optional[Union[str, LexicalNormalizerName]]
        text: str
        token_filters: Optional[list[Union[str, TokenFilterName]]]
        tokenizer_name: Optional[Union[str, LexicalTokenizerName]]

        @overload
        def __init__(
                self, 
                *, 
                analyzer_name: Optional[Union[str, LexicalAnalyzerName]] = ..., 
                char_filters: Optional[list[Union[str, CharFilterName]]] = ..., 
                normalizer_name: Optional[Union[str, LexicalNormalizerName]] = ..., 
                text: str, 
                token_filters: Optional[list[Union[str, TokenFilterName]]] = ..., 
                tokenizer_name: Optional[Union[str, LexicalTokenizerName]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AnalyzedTokenInfo(_Model):
        end_offset: int
        position: int
        start_offset: int
        token: str


    class azure.search.documents.indexes.models.AsciiFoldingTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.AsciiFoldingTokenFilter'):
        name: str
        odata_type: Literal["#AsciiFoldingTokenFilter"]
        preserve_original: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                preserve_original: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureActiveDirectoryApplicationCredentials(_Model):
        application_id: str
        application_secret: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                application_id: str, 
                application_secret: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureBlobKnowledgeSource(KnowledgeSource, discriminator='azureBlob'):
        azure_blob_parameters: AzureBlobKnowledgeSourceParameters
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.AZURE_BLOB]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                azure_blob_parameters: AzureBlobKnowledgeSourceParameters, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureBlobKnowledgeSourceParameters(_Model):
        connection_string: str
        container_name: str
        created_resources: Optional[CreatedResources]
        folder_path: Optional[str]
        graph_extraction: Optional[KnowledgeSourceGraphExtractionParameters]
        ingestion_parameters: Optional[KnowledgeSourceIngestionParameters]
        is_adls_gen2: Optional[bool]
        topic_graph: Optional[VectorQueryTopicGraph]

        @overload
        def __init__(
                self, 
                *, 
                connection_string: str, 
                container_name: str, 
                folder_path: Optional[str] = ..., 
                graph_extraction: Optional[KnowledgeSourceGraphExtractionParameters] = ..., 
                ingestion_parameters: Optional[KnowledgeSourceIngestionParameters] = ..., 
                is_adls_gen2: Optional[bool] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureMachineLearningParameters(_Model):
        authentication_key: Optional[str]
        model_name: Optional[Union[str, AIFoundryModelCatalogName]]
        region: Optional[str]
        resource_id: Optional[str]
        scoring_uri: str
        timeout: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                authentication_key: Optional[str] = ..., 
                model_name: Optional[Union[str, AIFoundryModelCatalogName]] = ..., 
                region: Optional[str] = ..., 
                resource_id: Optional[str] = ..., 
                scoring_uri: str, 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureMachineLearningSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Custom.AmlSkill'):
        authentication_key: Optional[str]
        context: str
        degree_of_parallelism: Optional[int]
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#AmlSkill"]
        outputs: list[OutputFieldMappingEntry]
        region: Optional[str]
        resource_id: Optional[str]
        scoring_uri: Optional[str]
        timeout: Optional[timedelta]

        @overload
        def __init__(
                self, 
                *, 
                authentication_key: Optional[str] = ..., 
                context: Optional[str] = ..., 
                degree_of_parallelism: Optional[int] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                region: Optional[str] = ..., 
                resource_id: Optional[str] = ..., 
                scoring_uri: Optional[str] = ..., 
                timeout: Optional[timedelta] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureMachineLearningVectorizer(VectorSearchVectorizer, discriminator='aml'):
        aml_parameters: Optional[AzureMachineLearningParameters]
        kind: Literal[VectorSearchVectorizerKind.AML]
        vectorizer_name: str

        @overload
        def __init__(
                self, 
                *, 
                aml_parameters: Optional[AzureMachineLearningParameters] = ..., 
                vectorizer_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureOpenAIEmbeddingSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.AzureOpenAIEmbeddingSkill'):
        api_key: Optional[str]
        auth_identity: Optional[SearchIndexerDataIdentity]
        context: str
        deployment_name: Optional[str]
        description: str
        dimensions: Optional[int]
        inputs: list[InputFieldMappingEntry]
        model_name: Optional[Union[str, AzureOpenAIModelName]]
        name: str
        odata_type: Literal["#AzureOpenAIEmbeddingSkill"]
        outputs: list[OutputFieldMappingEntry]
        resource_url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                api_key: Optional[str] = ..., 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                context: Optional[str] = ..., 
                deployment_name: Optional[str] = ..., 
                description: Optional[str] = ..., 
                dimensions: Optional[int] = ..., 
                inputs: list[InputFieldMappingEntry], 
                model_name: Optional[Union[str, AzureOpenAIModelName]] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                resource_url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureOpenAIModelName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GPT41 = "gpt-4.1"
        GPT41_MINI = "gpt-4.1-mini"
        GPT41_NANO = "gpt-4.1-nano"
        GPT4_O = "gpt-4o"
        GPT4_O_MINI = "gpt-4o-mini"
        GPT5 = "gpt-5"
        GPT51 = "gpt-5.1"
        GPT52 = "gpt-5.2"
        GPT54 = "gpt-5.4"
        GPT55 = "gpt-5.5"
        GPT56_LUNA = "gpt-5.6-luna"
        GPT56_SOL = "gpt-5.6-sol"
        GPT56_TERRA = "gpt-5.6-terra"
        GPT5_4_MINI = "gpt-5.4-mini"
        GPT5_4_NANO = "gpt-5.4-nano"
        GPT5_MINI = "gpt-5-mini"
        GPT5_NANO = "gpt-5-nano"
        GPT61_SOL = "gpt-6.1-sol"
        GPT6_ASTRA = "gpt-6-astra"
        GPT6_LUNA = "gpt-6-luna"
        GPT6_SOL = "gpt-6-sol"
        GPT_5_4_MINI = "gpt-5.4-mini"
        GPT_5_4_NANO = "gpt-5.4-nano"
        GPT_5_MINI = "gpt-5-mini"
        GPT_5_NANO = "gpt-5-nano"
        TEXT_EMBEDDING3_LARGE = "text-embedding-3-large"
        TEXT_EMBEDDING3_SMALL = "text-embedding-3-small"
        TEXT_EMBEDDING_ADA002 = "text-embedding-ada-002"


    class azure.search.documents.indexes.models.AzureOpenAITokenizerParameters(_Model):
        allowed_special_tokens: Optional[list[str]]
        encoder_model_name: Optional[Union[str, SplitSkillEncoderModelName]]

        @overload
        def __init__(
                self, 
                *, 
                allowed_special_tokens: Optional[list[str]] = ..., 
                encoder_model_name: Optional[Union[str, SplitSkillEncoderModelName]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureOpenAIVectorizer(VectorSearchVectorizer, discriminator='azureOpenAI'):
        kind: Literal[VectorSearchVectorizerKind.AZURE_OPEN_AI]
        parameters: Optional[AzureOpenAIVectorizerParameters]
        vectorizer_name: str

        @overload
        def __init__(
                self, 
                *, 
                parameters: Optional[AzureOpenAIVectorizerParameters] = ..., 
                vectorizer_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.AzureOpenAIVectorizerParameters(_Model):
        api_key: Optional[str]
        auth_identity: Optional[SearchIndexerDataIdentity]
        deployment_name: Optional[str]
        model_name: Optional[Union[str, AzureOpenAIModelName]]
        resource_url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                api_key: Optional[str] = ..., 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                deployment_name: Optional[str] = ..., 
                model_name: Optional[Union[str, AzureOpenAIModelName]] = ..., 
                resource_url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.BM25SimilarityAlgorithm(SimilarityAlgorithm, discriminator='#Microsoft.Azure.Search.BM25Similarity'):
        b: Optional[float]
        k1: Optional[float]
        odata_type: Literal["#BM25Similarity"]

        @overload
        def __init__(
                self, 
                *, 
                b: Optional[float] = ..., 
                k1: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.BinaryQuantizationCompression(VectorSearchCompression, discriminator='binaryQuantization'):
        compression_name: str
        kind: Literal[VectorSearchCompressionKind.BINARY_QUANTIZATION]
        rescoring_options: RescoringOptions
        truncation_dimension: int

        @overload
        def __init__(
                self, 
                *, 
                compression_name: str, 
                rescoring_options: Optional[RescoringOptions] = ..., 
                truncation_dimension: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.BlobIndexerDataToExtract(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALL_METADATA = "allMetadata"
        CONTENT_AND_METADATA = "contentAndMetadata"
        STORAGE_METADATA = "storageMetadata"


    class azure.search.documents.indexes.models.BlobIndexerImageAction(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GENERATE_NORMALIZED_IMAGES = "generateNormalizedImages"
        GENERATE_NORMALIZED_IMAGE_PER_PAGE = "generateNormalizedImagePerPage"
        NONE = "none"


    class azure.search.documents.indexes.models.BlobIndexerPDFTextRotationAlgorithm(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DETECT_ANGLES = "detectAngles"
        NONE = "none"


    class azure.search.documents.indexes.models.BlobIndexerParsingMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEFAULT = "default"
        DELIMITED_TEXT = "delimitedText"
        JSON = "json"
        JSON_ARRAY = "jsonArray"
        JSON_LINES = "jsonLines"
        MARKDOWN = "markdown"
        TEXT = "text"


    class azure.search.documents.indexes.models.CharFilter(_Model):
        name: str
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CharFilterName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HTML_STRIP = "html_strip"


    class azure.search.documents.indexes.models.ChatCompletionCommonModelParameters(_Model):
        frequency_penalty: Optional[float]
        max_tokens: Optional[int]
        model_name: Optional[str]
        presence_penalty: Optional[float]
        seed: Optional[int]
        stop: Optional[list[str]]
        temperature: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                frequency_penalty: Optional[float] = ..., 
                max_tokens: Optional[int] = ..., 
                model_name: Optional[str] = ..., 
                presence_penalty: Optional[float] = ..., 
                seed: Optional[int] = ..., 
                stop: Optional[list[str]] = ..., 
                temperature: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ChatCompletionExtraParametersBehavior(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DROP = "drop"
        ERROR = "error"
        PASS_THROUGH = "passThrough"


    class azure.search.documents.indexes.models.ChatCompletionResponseFormat(_Model):
        json_schema_properties: Optional[ChatCompletionSchemaProperties]
        type: Optional[Union[str, ChatCompletionResponseFormatType]]

        @overload
        def __init__(
                self, 
                *, 
                json_schema_properties: Optional[ChatCompletionSchemaProperties] = ..., 
                type: Optional[Union[str, ChatCompletionResponseFormatType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ChatCompletionResponseFormatType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        JSON_OBJECT = "jsonObject"
        JSON_SCHEMA = "jsonSchema"
        TEXT = "text"


    class azure.search.documents.indexes.models.ChatCompletionSchema(_Model):
        additional_properties: Optional[bool]
        properties: Optional[str]
        required: Optional[list[str]]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                additional_properties: Optional[bool] = ..., 
                properties: Optional[str] = ..., 
                required: Optional[list[str]] = ..., 
                type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ChatCompletionSchemaProperties(_Model):
        description: Optional[str]
        name: Optional[str]
        schema: Optional[ChatCompletionSchema]
        strict: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                name: Optional[str] = ..., 
                schema: Optional[ChatCompletionSchema] = ..., 
                strict: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ChatCompletionSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Custom.ChatCompletionSkill'):
        api_key: Optional[str]
        auth_identity: Optional[SearchIndexerDataIdentity]
        common_model_parameters: Optional[ChatCompletionCommonModelParameters]
        context: str
        description: str
        extra_parameters: Optional[dict[str, Any]]
        extra_parameters_behavior: Optional[Union[str, ChatCompletionExtraParametersBehavior]]
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#ChatCompletionSkill"]
        outputs: list[OutputFieldMappingEntry]
        response_format: Optional[ChatCompletionResponseFormat]
        uri: str

        @overload
        def __init__(
                self, 
                *, 
                api_key: Optional[str] = ..., 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                common_model_parameters: Optional[ChatCompletionCommonModelParameters] = ..., 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
                extra_parameters: Optional[dict[str, Any]] = ..., 
                extra_parameters_behavior: Optional[Union[str, ChatCompletionExtraParametersBehavior]] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                response_format: Optional[ChatCompletionResponseFormat] = ..., 
                uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CjkBigramTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.CjkBigramTokenFilter'):
        ignore_scripts: Optional[list[Union[str, CjkBigramTokenFilterScripts]]]
        name: str
        odata_type: Literal["#CjkBigramTokenFilter"]
        output_unigrams: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                ignore_scripts: Optional[list[Union[str, CjkBigramTokenFilterScripts]]] = ..., 
                name: str, 
                output_unigrams: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CjkBigramTokenFilterScripts(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HAN = "han"
        HANGUL = "hangul"
        HIRAGANA = "hiragana"
        KATAKANA = "katakana"


    class azure.search.documents.indexes.models.ClassicSimilarityAlgorithm(SimilarityAlgorithm, discriminator='#Microsoft.Azure.Search.ClassicSimilarity'):
        odata_type: Literal["#ClassicSimilarity"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ClassicTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.ClassicTokenizer'):
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#ClassicTokenizer"]

        @overload
        def __init__(
                self, 
                *, 
                max_token_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CognitiveServicesAccount(_Model):
        description: Optional[str]
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CognitiveServicesAccountKey(CognitiveServicesAccount, discriminator='#Microsoft.Azure.Search.CognitiveServicesByKey'):
        description: str
        key: str
        odata_type: Literal["#CognitiveServicesByKey"]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                key: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CommonGramTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.CommonGramTokenFilter'):
        common_words: list[str]
        ignore_case: Optional[bool]
        name: str
        odata_type: Literal["#CommonGramTokenFilter"]
        use_query_mode: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                common_words: list[str], 
                ignore_case: Optional[bool] = ..., 
                name: str, 
                use_query_mode: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ConditionalSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Util.ConditionalSkill'):
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#ConditionalSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ContentColumnMapping(_Model):
        name: str
        search_field_type: str
        source_field: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                search_field_type: str, 
                source_field: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


<<<<<<< HEAD
    class azure.search.documents.indexes.models.ContentUnderstandingSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Util.ContentUnderstandingSkill'):
        chunking_properties: Optional[ContentUnderstandingSkillChunkingProperties]
        context: str
        description: str
        extraction_options: Optional[list[Union[str, ContentUnderstandingSkillExtractionOptions]]]
        inputs: list[InputFieldMappingEntry]
        model_deployment: Optional[str]
        model_name: Optional[str]
        name: str
        odata_type: Literal["#ContentUnderstandingSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                chunking_properties: Optional[ContentUnderstandingSkillChunkingProperties] = ..., 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
<<<<<<< HEAD
                extraction_options: Optional[list[Union[str, ContentUnderstandingSkillExtractionOptions]]] = ..., 
                inputs: list[InputFieldMappingEntry],
                model_deployment: Optional[str] = ..., 
                model_name: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: List[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ContentUnderstandingSkillChunkingMethod(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FIXED_SIZE = "fixedSize"
        SEMANTIC = "semantic"


    class azure.search.documents.indexes.models.ContentUnderstandingSkillChunkingProperties(_Model):
        maximum_length: Optional[int]
        method: Optional[Union[str, ContentUnderstandingSkillChunkingMethod]]
        overlap_length: Optional[int]
        unit: Optional[Union[str, ContentUnderstandingSkillChunkingUnit]]

        @overload
        def __init__(
                self, 
                *, 
                maximum_length: Optional[int] = ..., 
                method: Optional[Union[str, ContentUnderstandingSkillChunkingMethod]] = ..., 
                overlap_length: Optional[int] = ..., 
                unit: Optional[Union[str, ContentUnderstandingSkillChunkingUnit]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ContentUnderstandingSkillChunkingUnit(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHARACTERS = "characters"
        TOKENS = "tokens"


    class azure.search.documents.indexes.models.ContentUnderstandingSkillExtractionOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMAGES = "images"
        LOCATION_METADATA = "locationMetadata"


    class azure.search.documents.indexes.models.CorsOptions(_Model):
        allowed_origins: list[str]
        max_age_in_seconds: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                allowed_origins: list[str], 
                max_age_in_seconds: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CreatedResources(_Model):


    class azure.search.documents.indexes.models.CustomAnalyzer(LexicalAnalyzer, discriminator='#Microsoft.Azure.Search.CustomAnalyzer'):
        char_filters: Optional[list[Union[str, CharFilterName]]]
        name: str
        odata_type: Literal["#CustomAnalyzer"]
        token_filters: Optional[list[Union[str, TokenFilterName]]]
        tokenizer_name: Union[str, LexicalTokenizerName]

        @overload
        def __init__(
                self, 
                *, 
                char_filters: Optional[list[Union[str, CharFilterName]]] = ..., 
                name: str, 
                token_filters: Optional[list[Union[str, TokenFilterName]]] = ..., 
                tokenizer_name: Union[str, LexicalTokenizerName]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CustomEntity(_Model):
        accent_sensitive: Optional[bool]
        aliases: Optional[list[CustomEntityAlias]]
        case_sensitive: Optional[bool]
        default_accent_sensitive: Optional[bool]
        default_case_sensitive: Optional[bool]
        default_fuzzy_edit_distance: Optional[int]
        description: Optional[str]
        fuzzy_edit_distance: Optional[int]
        id: Optional[str]
        name: str
        subtype: Optional[str]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                accent_sensitive: Optional[bool] = ..., 
                aliases: Optional[list[CustomEntityAlias]] = ..., 
                case_sensitive: Optional[bool] = ..., 
                default_accent_sensitive: Optional[bool] = ..., 
                default_case_sensitive: Optional[bool] = ..., 
                default_fuzzy_edit_distance: Optional[int] = ..., 
                description: Optional[str] = ..., 
                fuzzy_edit_distance: Optional[int] = ..., 
                id: Optional[str] = ..., 
                name: str, 
                subtype: Optional[str] = ..., 
                type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CustomEntityAlias(_Model):
        accent_sensitive: Optional[bool]
        case_sensitive: Optional[bool]
        fuzzy_edit_distance: Optional[int]
        text: str

        @overload
        def __init__(
                self, 
                *, 
                accent_sensitive: Optional[bool] = ..., 
                case_sensitive: Optional[bool] = ..., 
                fuzzy_edit_distance: Optional[int] = ..., 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CustomEntityLookupSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.CustomEntityLookupSkill'):
        context: str
        default_language_code: Optional[Union[str, CustomEntityLookupSkillLanguage]]
        description: str
        entities_definition_uri: Optional[str]
        global_default_accent_sensitive: Optional[bool]
        global_default_case_sensitive: Optional[bool]
        global_default_fuzzy_edit_distance: Optional[int]
        inline_entities_definition: Optional[list[CustomEntity]]
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#CustomEntityLookupSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_language_code: Optional[Union[str, CustomEntityLookupSkillLanguage]] = ..., 
                description: Optional[str] = ..., 
                entities_definition_uri: Optional[str] = ..., 
                global_default_accent_sensitive: Optional[bool] = ..., 
                global_default_case_sensitive: Optional[bool] = ..., 
                global_default_fuzzy_edit_distance: Optional[int] = ..., 
                inline_entities_definition: Optional[list[CustomEntity]] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.CustomEntityLookupSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DA = "da"
        DE = "de"
        EN = "en"
        ES = "es"
        FI = "fi"
        FR = "fr"
        IT = "it"
        KO = "ko"
        PT = "pt"


    class azure.search.documents.indexes.models.CustomNormalizer(LexicalNormalizer, discriminator='#Microsoft.Azure.Search.CustomNormalizer'):
        char_filters: Optional[list[Union[str, CharFilterName]]]
        name: str
        odata_type: Literal["#CustomNormalizer"]
        token_filters: Optional[list[Union[str, TokenFilterName]]]

        @overload
        def __init__(
                self, 
                *, 
                char_filters: Optional[list[Union[str, CharFilterName]]] = ..., 
                name: str, 
                token_filters: Optional[list[Union[str, TokenFilterName]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DataChangeDetectionPolicy(_Model):
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DataDeletionDetectionPolicy(_Model):
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DataSourceCredentials(_Model):
        connection_string: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                connection_string: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DefaultCognitiveServicesAccount(CognitiveServicesAccount, discriminator='#Microsoft.Azure.Search.DefaultCognitiveServices'):
        description: str
        odata_type: Literal["#DefaultCognitiveServices"]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DictionaryDecompounderTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.DictionaryDecompounderTokenFilter'):
        max_subword_size: Optional[int]
        min_subword_size: Optional[int]
        min_word_size: Optional[int]
        name: str
        odata_type: Literal["#DictionaryDecompounderTokenFilter"]
        only_longest_match: Optional[bool]
        word_list: list[str]

        @overload
        def __init__(
                self, 
                *, 
                max_subword_size: Optional[int] = ..., 
                min_subword_size: Optional[int] = ..., 
                min_word_size: Optional[int] = ..., 
                name: str, 
                only_longest_match: Optional[bool] = ..., 
                word_list: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DistanceScoringFunction(_DistanceScoringFunction, ScoringFunction, discriminator='distance'):
        type: Literal["distance"]

        @overload
        def __init__(
                self, 
                *, 
                boost: float, 
                field_name: str, 
                interpolation: Optional[Union[str, ScoringFunctionInterpolation]] = ..., 
                parameters: DistanceScoringParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DistanceScoringParameters(_Model):
        boosting_distance: float
        reference_point_parameter: str

        @overload
        def __init__(
                self, 
                *, 
                boosting_distance: float, 
                reference_point_parameter: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DocumentExtractionSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Util.DocumentExtractionSkill'):
        configuration: Optional[dict[str, Any]]
        context: str
        data_to_extract: Optional[str]
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#DocumentExtractionSkill"]
        outputs: list[OutputFieldMappingEntry]
        parsing_mode: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                configuration: Optional[dict[str, Any]] = ..., 
                context: Optional[str] = ..., 
                data_to_extract: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                parsing_mode: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DocumentIntelligenceLayoutSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Util.DocumentIntelligenceLayoutSkill'):
        chunking_properties: Optional[DocumentIntelligenceLayoutSkillChunkingProperties]
        context: str
        description: str
        extraction_options: Optional[list[Union[str, DocumentIntelligenceLayoutSkillExtractionOptions]]]
        inputs: list[InputFieldMappingEntry]
        markdown_header_depth: Optional[Union[str, DocumentIntelligenceLayoutSkillMarkdownHeaderDepth]]
        name: str
        odata_type: Literal["#DocumentIntelligenceLayoutSkill"]
        output_format: Optional[Union[str, DocumentIntelligenceLayoutSkillOutputFormat]]
        output_mode: Optional[Union[str, DocumentIntelligenceLayoutSkillOutputMode]]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                chunking_properties: Optional[DocumentIntelligenceLayoutSkillChunkingProperties] = ..., 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
                extraction_options: Optional[list[Union[str, DocumentIntelligenceLayoutSkillExtractionOptions]]] = ..., 
                inputs: list[InputFieldMappingEntry], 
                markdown_header_depth: Optional[Union[str, DocumentIntelligenceLayoutSkillMarkdownHeaderDepth]] = ..., 
                name: Optional[str] = ..., 
                output_format: Optional[Union[str, DocumentIntelligenceLayoutSkillOutputFormat]] = ..., 
                output_mode: Optional[Union[str, DocumentIntelligenceLayoutSkillOutputMode]] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DocumentIntelligenceLayoutSkillChunkingProperties(_Model):
        maximum_length: Optional[int]
        overlap_length: Optional[int]
        unit: Optional[Union[str, DocumentIntelligenceLayoutSkillChunkingUnit]]

        @overload
        def __init__(
                self, 
                *, 
                maximum_length: Optional[int] = ..., 
                overlap_length: Optional[int] = ..., 
                unit: Optional[Union[str, DocumentIntelligenceLayoutSkillChunkingUnit]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.DocumentIntelligenceLayoutSkillChunkingUnit(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHARACTERS = "characters"


    class azure.search.documents.indexes.models.DocumentIntelligenceLayoutSkillExtractionOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMAGES = "images"
        LOCATION_METADATA = "locationMetadata"


    class azure.search.documents.indexes.models.DocumentIntelligenceLayoutSkillMarkdownHeaderDepth(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        H1 = "h1"
        H2 = "h2"
        H3 = "h3"
        H4 = "h4"
        H5 = "h5"
        H6 = "h6"


    class azure.search.documents.indexes.models.DocumentIntelligenceLayoutSkillOutputFormat(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MARKDOWN = "markdown"
        TEXT = "text"


    class azure.search.documents.indexes.models.DocumentIntelligenceLayoutSkillOutputMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ONE_TO_MANY = "oneToMany"


    class azure.search.documents.indexes.models.DocumentKeysOrIds(_Model):
        datasource_document_ids: Optional[list[str]]
        document_keys: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                datasource_document_ids: Optional[list[str]] = ..., 
                document_keys: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.EdgeNGramTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.EdgeNGramTokenFilter'):
        max_gram: Optional[int]
        min_gram: Optional[int]
        name: str
        odata_type: Literal["#EdgeNGramTokenFilter"]
        side: Optional[Union[str, EdgeNGramTokenFilterSide]]

        @overload
        def __init__(
                self, 
                *, 
                max_gram: Optional[int] = ..., 
                min_gram: Optional[int] = ..., 
                name: str, 
                side: Optional[Union[str, EdgeNGramTokenFilterSide]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.EdgeNGramTokenFilterSide(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BACK = "back"
        FRONT = "front"


    class azure.search.documents.indexes.models.EdgeNGramTokenFilterV2(TokenFilter, discriminator='#Microsoft.Azure.Search.EdgeNGramTokenFilterV2'):
        max_gram: Optional[int]
        min_gram: Optional[int]
        name: str
        odata_type: Literal["#EdgeNGramTokenFilterV2"]
        side: Optional[Union[str, EdgeNGramTokenFilterSide]]

        @overload
        def __init__(
                self, 
                *, 
                max_gram: Optional[int] = ..., 
                min_gram: Optional[int] = ..., 
                name: str, 
                side: Optional[Union[str, EdgeNGramTokenFilterSide]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.EdgeNGramTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.EdgeNGramTokenizer'):
        max_gram: Optional[int]
        min_gram: Optional[int]
        name: str
        odata_type: Literal["#EdgeNGramTokenizer"]
        token_chars: Optional[list[Union[str, TokenCharacterKind]]]

        @overload
        def __init__(
                self, 
                *, 
                max_gram: Optional[int] = ..., 
                min_gram: Optional[int] = ..., 
                name: str, 
                token_chars: Optional[list[Union[str, TokenCharacterKind]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ElisionTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.ElisionTokenFilter'):
        articles: Optional[list[str]]
        name: str
        odata_type: Literal["#ElisionTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                articles: Optional[list[str]] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.EmbeddingColumnMapping(_Model):
        name: str
        source_field: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                source_field: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.EntityCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATETIME = "datetime"
        EMAIL = "email"
        LOCATION = "location"
        ORGANIZATION = "organization"
        PERSON = "person"
        QUANTITY = "quantity"
        URL = "url"


    class azure.search.documents.indexes.models.EntityLinkingSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.V3.EntityLinkingSkill'):
        context: str
        default_language_code: Optional[str]
        description: str
        inputs: list[InputFieldMappingEntry]
        minimum_precision: Optional[float]
        model_version: Optional[str]
        name: str
        odata_type: Literal["#EntityLinkingSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_language_code: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                minimum_precision: Optional[float] = ..., 
                model_version: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.EntityRecognitionSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AR = "ar"
        CS = "cs"
        DA = "da"
        DE = "de"
        EL = "el"
        EN = "en"
        ES = "es"
        FI = "fi"
        FR = "fr"
        HU = "hu"
        IT = "it"
        JA = "ja"
        KO = "ko"
        NL = "nl"
        NO = "no"
        PL = "pl"
        PT_BR = "pt-BR"
        PT_PT = "pt-PT"
        RU = "ru"
        SV = "sv"
        TR = "tr"
        ZH_HANS = "zh-Hans"
        ZH_HANT = "zh-Hant"


    class azure.search.documents.indexes.models.EntityRecognitionSkillV3(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.V3.EntityRecognitionSkill'):
        categories: Optional[list[Union[str, EntityCategory]]]
        context: str
        default_language_code: Optional[Union[str, EntityRecognitionSkillLanguage]]
        description: str
        inputs: list[InputFieldMappingEntry]
        minimum_precision: Optional[float]
        model_version: Optional[str]
        name: str
        odata_type: Literal["#EntityRecognitionSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                categories: Optional[list[Union[str, EntityCategory]]] = ..., 
                context: Optional[str] = ..., 
                default_language_code: Optional[Union[str, EntityRecognitionSkillLanguage]] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                minimum_precision: Optional[float] = ..., 
                model_version: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.EntraAppAuthentication(_Model):
        application_id: str
        federated_credential_id: str
        tenant_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                application_id: str, 
                federated_credential_id: str, 
                tenant_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ExhaustiveKnnAlgorithmConfiguration(VectorSearchAlgorithmConfiguration, discriminator='exhaustiveKnn'):
        kind: Literal[VectorSearchAlgorithmKind.EXHAUSTIVE_KNN]
        name: str
        parameters: Optional[ExhaustiveKnnParameters]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                parameters: Optional[ExhaustiveKnnParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ExhaustiveKnnParameters(_Model):
        metric: Optional[Union[str, VectorSearchAlgorithmMetric]]

        @overload
        def __init__(
                self, 
                *, 
                metric: Optional[Union[str, VectorSearchAlgorithmMetric]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FabricDataAgentKnowledgeSource(KnowledgeSource, discriminator='fabricDataAgent'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        fabric_data_agent_parameters: FabricDataAgentKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.FABRIC_DATA_AGENT]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                fabric_data_agent_parameters: FabricDataAgentKnowledgeSourceParameters, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FabricDataAgentKnowledgeSourceParameters(_Model):
        data_agent_id: str
        workspace_id: str

        @overload
        def __init__(
                self, 
                *, 
                data_agent_id: str, 
                workspace_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FabricOntologyKnowledgeSource(KnowledgeSource, discriminator='fabricOntology'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        fabric_ontology_parameters: FabricOntologyKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.FABRIC_ONTOLOGY]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                fabric_ontology_parameters: FabricOntologyKnowledgeSourceParameters, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FabricOntologyKnowledgeSourceParameters(_Model):
        ontology_id: str
        workspace_id: str

        @overload
        def __init__(
                self, 
                *, 
                ontology_id: str, 
                workspace_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FieldMapping(_Model):
        mapping_function: Optional[FieldMappingFunction]
        source_field_name: str
        target_field_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                mapping_function: Optional[FieldMappingFunction] = ..., 
                source_field_name: str, 
                target_field_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FieldMappingFunction(_Model):
        name: str
        parameters: Optional[dict[str, Any]]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                parameters: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FileKnowledgeSource(KnowledgeSource, discriminator='file'):
        cors_options: Optional[CorsOptions]
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        file_parameters: FileKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.FILE]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                cors_options: Optional[CorsOptions] = ..., 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                file_parameters: FileKnowledgeSourceParameters, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FileKnowledgeSourceExtractionMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MINIMAL = "minimal"
        STANDARD = "standard"


    class azure.search.documents.indexes.models.FileKnowledgeSourceParameters(_Model):
        created_resources: Optional[CreatedResources]
        ingestion_parameters: Optional[KnowledgeSourceIngestionParameters]

        @overload
        def __init__(
                self, 
                *, 
                ingestion_parameters: Optional[KnowledgeSourceIngestionParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FileUploadMetadata(_Model):
        file_name: Optional[str]
        metadata: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                file_name: Optional[str] = ..., 
                metadata: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FreshnessScoringFunction(_FreshnessScoringFunction, ScoringFunction, discriminator='freshness'):
        type: Literal["freshness"]

        @overload
        def __init__(
                self, 
                *, 
                boost: float, 
                field_name: str, 
                interpolation: Optional[Union[str, ScoringFunctionInterpolation]] = ..., 
                parameters: FreshnessScoringParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.FreshnessScoringParameters(_Model):
        boosting_duration: timedelta

        @overload
        def __init__(
                self, 
                *, 
                boosting_duration: timedelta
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.GetIndexStatisticsResult(_Model):
        document_count: int
        storage_size: int
        vector_index_size: int


    class azure.search.documents.indexes.models.GraphFieldMappings(_Model):
        assertion_id_field: str
        confidence_field: str
        fact_id_field: str
        graph_name_field: str
        object_bool_field: str
        object_confidence_field: str
        object_date_time_field: str
        object_double_field: str
        object_field: str
        object_id_display_name_field: str
        object_id_field: str
        object_string_field: str
        object_type_field: str
        predicate_confidence_field: str
        predicate_field: str
        source_chunk_id_field: str
        source_parent_id_field: str
        subject_confidence_field: str
        subject_field: str
        subject_id_display_name_field: str
        subject_id_field: str
        subject_type_field: str

        @overload
        def __init__(
                self, 
                *, 
                assertion_id_field: str, 
                confidence_field: str, 
                fact_id_field: str, 
                graph_name_field: str, 
                object_bool_field: str, 
                object_confidence_field: str, 
                object_date_time_field: str, 
                object_double_field: str, 
                object_field: str, 
                object_id_display_name_field: str, 
                object_id_field: str, 
                object_string_field: str, 
                object_type_field: str, 
                predicate_confidence_field: str, 
                predicate_field: str, 
                source_chunk_id_field: str, 
                source_parent_id_field: str, 
                subject_confidence_field: str, 
                subject_field: str, 
                subject_id_display_name_field: str, 
                subject_id_field: str, 
                subject_type_field: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.GraphProfile(_Model):
        fields: GraphFieldMappings
        kind: Union[str, GraphProfileKind]
        provenance_index_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                fields: GraphFieldMappings, 
                kind: Union[str, GraphProfileKind], 
                provenance_index_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.GraphProfileKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EDGE_LIST = "edgeList"


    class azure.search.documents.indexes.models.HighWaterMarkChangeDetectionPolicy(DataChangeDetectionPolicy, discriminator='#Microsoft.Azure.Search.HighWaterMarkChangeDetectionPolicy'):
        high_water_mark_column_name: str
        odata_type: Literal["#HighWaterMarkChangeDetectionPolicy"]

        @overload
        def __init__(
                self, 
                *, 
                high_water_mark_column_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.HnswAlgorithmConfiguration(VectorSearchAlgorithmConfiguration, discriminator='hnsw'):
        kind: Literal[VectorSearchAlgorithmKind.HNSW]
        name: str
        parameters: Optional[HnswParameters]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                parameters: Optional[HnswParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.HnswParameters(_Model):
        ef_construction: Optional[int]
        ef_search: Optional[int]
        m: Optional[int]
        metric: Optional[Union[str, VectorSearchAlgorithmMetric]]

        @overload
        def __init__(
                self, 
                *, 
                ef_construction: Optional[int] = ..., 
                ef_search: Optional[int] = ..., 
                m: Optional[int] = ..., 
                metric: Optional[Union[str, VectorSearchAlgorithmMetric]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ImageAnalysisSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Vision.ImageAnalysisSkill'):
        context: str
        default_language_code: Optional[Union[str, ImageAnalysisSkillLanguage]]
        description: str
        details: Optional[list[Union[str, ImageDetail]]]
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#ImageAnalysisSkill"]
        outputs: list[OutputFieldMappingEntry]
        visual_features: Optional[list[Union[str, VisualFeature]]]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_language_code: Optional[Union[str, ImageAnalysisSkillLanguage]] = ..., 
                description: Optional[str] = ..., 
                details: Optional[list[Union[str, ImageDetail]]] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                visual_features: Optional[list[Union[str, VisualFeature]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ImageAnalysisSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AR = "ar"
        AZ = "az"
        BG = "bg"
        BS = "bs"
        CA = "ca"
        CS = "cs"
        CY = "cy"
        DA = "da"
        DE = "de"
        EL = "el"
        EN = "en"
        ES = "es"
        ET = "et"
        EU = "eu"
        FI = "fi"
        FR = "fr"
        GA = "ga"
        GL = "gl"
        HE = "he"
        HI = "hi"
        HR = "hr"
        HU = "hu"
        ID = "id"
        IT = "it"
        JA = "ja"
        KK = "kk"
        KO = "ko"
        LT = "lt"
        LV = "lv"
        MK = "mk"
        MS = "ms"
        NB = "nb"
        NL = "nl"
        PL = "pl"
        PRS = "prs"
        PT = "pt"
        PT_BR = "pt-BR"
        PT_PT = "pt-PT"
        RO = "ro"
        RU = "ru"
        SK = "sk"
        SL = "sl"
        SR_CYRL = "sr-Cyrl"
        SR_LATN = "sr-Latn"
        SV = "sv"
        TH = "th"
        TR = "tr"
        UK = "uk"
        VI = "vi"
        ZH = "zh"
        ZH_HANS = "zh-Hans"
        ZH_HANT = "zh-Hant"


    class azure.search.documents.indexes.models.ImageDetail(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CELEBRITIES = "celebrities"
        LANDMARKS = "landmarks"


    class azure.search.documents.indexes.models.IndexProjectionMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INCLUDE_INDEXING_PARENT_DOCUMENTS = "includeIndexingParentDocuments"
        SKIP_INDEXING_PARENT_DOCUMENTS = "skipIndexingParentDocuments"


    class azure.search.documents.indexes.models.IndexStatisticsSummary(_Model):
        document_count: int
        name: str
        storage_size: int
        vector_index_size: int

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexedOneLakeKnowledgeSource(KnowledgeSource, discriminator='indexedOneLake'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        indexed_one_lake_parameters: IndexedOneLakeKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.INDEXED_ONELAKE]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                indexed_one_lake_parameters: IndexedOneLakeKnowledgeSourceParameters, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexedOneLakeKnowledgeSourceParameters(_Model):
        created_resources: Optional[CreatedResources]
        fabric_workspace_id: str
        ingestion_parameters: Optional[KnowledgeSourceIngestionParameters]
        lakehouse_id: str
        target_path: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                fabric_workspace_id: str, 
                ingestion_parameters: Optional[KnowledgeSourceIngestionParameters] = ..., 
                lakehouse_id: str, 
                target_path: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexedSharePointContainerName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALL_SITE_CONTENT = "allSiteContent"
        ALL_SITE_LIBRARIES = "allSiteLibraries"
        ALL_SITE_LISTS = "allSiteLists"
        ALL_SITE_PAGES = "allSitePages"
        DEFAULT_SITE_LIBRARY = "defaultSiteLibrary"
        USE_QUERY = "useQuery"


    class azure.search.documents.indexes.models.IndexedSharePointKnowledgeSource(KnowledgeSource, discriminator='indexedSharePoint'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        indexed_share_point_parameters: IndexedSharePointKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.INDEXED_SHARE_POINT]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                indexed_share_point_parameters: IndexedSharePointKnowledgeSourceParameters, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexedSharePointKnowledgeSourceParameters(_Model):
        connection_string: str
        container_name: Union[str, IndexedSharePointContainerName]
        created_resources: Optional[CreatedResources]
        ingestion_parameters: Optional[KnowledgeSourceIngestionParameters]
        query: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                connection_string: str, 
                container_name: Union[str, IndexedSharePointContainerName], 
                ingestion_parameters: Optional[KnowledgeSourceIngestionParameters] = ..., 
                query: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexedSqlKnowledgeSource(KnowledgeSource, discriminator='indexedSql'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        indexed_sql_parameters: IndexedSqlKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.INDEXED_SQL]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                indexed_sql_parameters: IndexedSqlKnowledgeSourceParameters, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexedSqlKnowledgeSourceParameters(_Model):
        connection_string: str
        content_columns: Optional[list[ContentColumnMapping]]
        created_resources: Optional[CreatedResources]
        embedding_columns: Optional[list[EmbeddingColumnMapping]]
        high_water_mark_column_name: Optional[str]
        ingestion_parameters: Optional[KnowledgeSourceIngestionParameters]
        table_or_view: str

        @overload
        def __init__(
                self, 
                *, 
                connection_string: str, 
                content_columns: Optional[list[ContentColumnMapping]] = ..., 
                embedding_columns: Optional[list[EmbeddingColumnMapping]] = ..., 
                high_water_mark_column_name: Optional[str] = ..., 
                ingestion_parameters: Optional[KnowledgeSourceIngestionParameters] = ..., 
                table_or_view: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexerCurrentState(_Model):
        all_docs_final_tracking_state: Optional[str]
        all_docs_initial_tracking_state: Optional[str]
        mode: Optional[Union[str, IndexingMode]]
        reset_datasource_document_ids: Optional[list[str]]
        reset_docs_final_tracking_state: Optional[str]
        reset_docs_initial_tracking_state: Optional[str]
        reset_document_keys: Optional[list[str]]
        resync_final_tracking_state: Optional[str]
        resync_initial_tracking_state: Optional[str]


    class azure.search.documents.indexes.models.IndexerExecutionEnvironment(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PRIVATE = "private"
        STANDARD = "standard"


    class azure.search.documents.indexes.models.IndexerExecutionResult(_Model):
        end_time: Optional[datetime]
        error_message: Optional[str]
        errors: list[SearchIndexerError]
        failed_item_count: int
        final_tracking_state: Optional[str]
        initial_tracking_state: Optional[str]
        item_count: int
        mode: Optional[Union[str, IndexingMode]]
        start_time: Optional[datetime]
        status: Union[str, IndexerExecutionStatus]
        status_detail: Optional[Union[str, IndexerExecutionStatusDetail]]
        warnings: list[SearchIndexerWarning]


    class azure.search.documents.indexes.models.IndexerExecutionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IN_PROGRESS = "inProgress"
        RESET = "reset"
        SUCCESS = "success"
        TRANSIENT_FAILURE = "transientFailure"


    class azure.search.documents.indexes.models.IndexerExecutionStatusDetail(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RESET_DOCS = "resetDocs"
        RESYNC = "resync"


    class azure.search.documents.indexes.models.IndexerPermissionOption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GROUP_IDS = "groupIds"
        ONE_LAKE_LAKEHOUSE_ID = "oneLakeLakehouseId"
        ONE_LAKE_PARENT_FOLDERS = "oneLakeParentFolders"
        RBAC_SCOPE = "rbacScope"
        USER_IDS = "userIds"


    class azure.search.documents.indexes.models.IndexerResyncBody(_Model):
        options: Optional[list[Union[str, IndexerResyncOption]]]

        @overload
        def __init__(
                self, 
                *, 
                options: Optional[list[Union[str, IndexerResyncOption]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexerResyncOption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PERMISSIONS = "permissions"


    class azure.search.documents.indexes.models.IndexerRuntime(_Model):
        beginning_time: datetime
        ending_time: datetime
        remaining_seconds: Optional[int]
        used_seconds: int

        @overload
        def __init__(
                self, 
                *, 
                beginning_time: datetime, 
                ending_time: datetime, 
                remaining_seconds: Optional[int] = ..., 
                used_seconds: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexerStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ERROR = "error"
        RUNNING = "running"
        UNKNOWN = "unknown"


    class azure.search.documents.indexes.models.IndexingMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INDEXING_ALL_DOCS = "indexingAllDocs"
        INDEXING_RESET_DOCS = "indexingResetDocs"
        INDEXING_RESYNC = "indexingResync"


    class azure.search.documents.indexes.models.IndexingParameters(_Model):
        batch_size: Optional[int]
        configuration: Optional[IndexingParametersConfiguration]
        max_failed_items: Optional[int]
        max_failed_items_per_batch: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                batch_size: Optional[int] = ..., 
                configuration: Optional[IndexingParametersConfiguration] = ..., 
                max_failed_items: Optional[int] = ..., 
                max_failed_items_per_batch: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexingParametersConfiguration(_Model):
        allow_skillset_to_read_file_data: Optional[bool]
        data_to_extract: Optional[Union[str, BlobIndexerDataToExtract]]
        delimited_text_delimiter: Optional[str]
        delimited_text_headers: Optional[str]
        document_root: Optional[str]
        excluded_file_name_extensions: Optional[str]
        execution_environment: Optional[Union[str, IndexerExecutionEnvironment]]
        fail_on_unprocessable_document: Optional[bool]
        fail_on_unsupported_content_type: Optional[bool]
        first_line_contains_headers: Optional[bool]
        image_action: Optional[Union[str, BlobIndexerImageAction]]
        index_storage_metadata_only_for_oversized_documents: Optional[bool]
        indexed_file_name_extensions: Optional[str]
        markdown_header_depth: Optional[Union[str, MarkdownHeaderDepth]]
        markdown_parsing_submode: Optional[Union[str, MarkdownParsingSubmode]]
        parsing_mode: Optional[Union[str, BlobIndexerParsingMode]]
        pdf_text_rotation_algorithm: Optional[Union[str, BlobIndexerPDFTextRotationAlgorithm]]
        query_timeout: Optional[str]
        refresh_all_acls: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                allow_skillset_to_read_file_data: Optional[bool] = ..., 
                data_to_extract: Optional[Union[str, BlobIndexerDataToExtract]] = ..., 
                delimited_text_delimiter: Optional[str] = ..., 
                delimited_text_headers: Optional[str] = ..., 
                document_root: Optional[str] = ..., 
                excluded_file_name_extensions: Optional[str] = ..., 
                execution_environment: Optional[Union[str, IndexerExecutionEnvironment]] = ..., 
                fail_on_unprocessable_document: Optional[bool] = ..., 
                fail_on_unsupported_content_type: Optional[bool] = ..., 
                first_line_contains_headers: Optional[bool] = ..., 
                image_action: Optional[Union[str, BlobIndexerImageAction]] = ..., 
                index_storage_metadata_only_for_oversized_documents: Optional[bool] = ..., 
                indexed_file_name_extensions: Optional[str] = ..., 
                markdown_header_depth: Optional[Union[str, MarkdownHeaderDepth]] = ..., 
                markdown_parsing_submode: Optional[Union[str, MarkdownParsingSubmode]] = ..., 
                parsing_mode: Optional[Union[str, BlobIndexerParsingMode]] = ..., 
                pdf_text_rotation_algorithm: Optional[Union[str, BlobIndexerPDFTextRotationAlgorithm]] = ..., 
                query_timeout: Optional[str] = ..., 
                refresh_all_acls: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.IndexingSchedule(_Model):
        interval: timedelta
        start_time: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                interval: timedelta, 
                start_time: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.InputFieldMappingEntry(_Model):
        inputs: Optional[list[InputFieldMappingEntry]]
        name: str
        source: Optional[str]
        source_context: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                inputs: Optional[list[InputFieldMappingEntry]] = ..., 
                name: str, 
                source: Optional[str] = ..., 
                source_context: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KeepTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.KeepTokenFilter'):
        keep_words: list[str]
        lower_case_keep_words: Optional[bool]
        name: str
        odata_type: Literal["#KeepTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                keep_words: list[str], 
                lower_case_keep_words: Optional[bool] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KeyPhraseExtractionSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.KeyPhraseExtractionSkill'):
        context: str
        default_language_code: Optional[Union[str, KeyPhraseExtractionSkillLanguage]]
        description: str
        inputs: list[InputFieldMappingEntry]
        max_key_phrase_count: Optional[int]
        model_version: Optional[str]
        name: str
        odata_type: Literal["#KeyPhraseExtractionSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_language_code: Optional[Union[str, KeyPhraseExtractionSkillLanguage]] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                max_key_phrase_count: Optional[int] = ..., 
                model_version: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KeyPhraseExtractionSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DA = "da"
        DE = "de"
        EN = "en"
        ES = "es"
        FI = "fi"
        FR = "fr"
        IT = "it"
        JA = "ja"
        KO = "ko"
        NL = "nl"
        NO = "no"
        PL = "pl"
        PT_BR = "pt-BR"
        PT_PT = "pt-PT"
        RU = "ru"
        SV = "sv"


    class azure.search.documents.indexes.models.KeywordMarkerTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.KeywordMarkerTokenFilter'):
        ignore_case: Optional[bool]
        keywords: list[str]
        name: str
        odata_type: Literal["#KeywordMarkerTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                ignore_case: Optional[bool] = ..., 
                keywords: list[str], 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KeywordTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.KeywordTokenizer'):
        buffer_size: Optional[int]
        name: str
        odata_type: Literal["#KeywordTokenizer"]

        @overload
        def __init__(
                self, 
                *, 
                buffer_size: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KeywordTokenizerV2(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.KeywordTokenizerV2'):
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#KeywordTokenizerV2"]

        @overload
        def __init__(
                self, 
                *, 
                max_token_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBase(_KnowledgeBase):

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseAzureOpenAIModel(KnowledgeBaseModel, discriminator='azureOpenAI'):
        azure_open_ai_parameters: AzureOpenAIVectorizerParameters
        kind: Literal[KnowledgeBaseModelKind.AZURE_OPEN_AI]

        @overload
        def __init__(
                self, 
                *, 
                azure_open_ai_parameters: AzureOpenAIVectorizerParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseMicrosoftRetriever1Model(KnowledgeBaseModel, discriminator='microsoftRetriever1'):
        kind: Literal[KnowledgeBaseModelKind.MICROSOFT_RETRIEVER1]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseModel(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseModelKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_OPEN_AI = "azureOpenAI"
        MICROSOFT_RETRIEVER1 = "microsoftRetriever1"
        OPEN_AI_COMPATIBLE = "openAICompatible"


    class azure.search.documents.indexes.models.KnowledgeBaseOpenAICompatibleModel(KnowledgeBaseModel, discriminator='openAICompatible'):
        kind: Literal[KnowledgeBaseModelKind.OPEN_AI_COMPATIBLE]
        open_ai_compatible_parameters: KnowledgeBaseOpenAICompatibleParameters

        @overload
        def __init__(
                self, 
                *, 
                open_ai_compatible_parameters: KnowledgeBaseOpenAICompatibleParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseOpenAICompatibleParameters(_Model):
        auth_identity: Optional[SearchIndexerDataIdentity]
        headers: Optional[dict[str, str]]
        managed_identity_audience: Optional[str]
        model_name: Union[str, AzureOpenAIModelName]
        uri: str

        @overload
        def __init__(
                self, 
                *, 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                headers: Optional[dict[str, str]] = ..., 
                managed_identity_audience: Optional[str] = ..., 
                model_name: Union[str, AzureOpenAIModelName], 
                uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseRetrieveDefaults(_Model):
        max_output_documents: Optional[int]
        max_output_size_in_tokens: Optional[int]
        max_runtime_in_seconds: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_output_documents: Optional[int] = ..., 
                max_output_size_in_tokens: Optional[int] = ..., 
                max_runtime_in_seconds: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseTool(_Model):
        description: str
        knowledge_sources: list[KnowledgeBaseToolKnowledgeSourceReference]
        name: str
        retrieval_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort]
        retrieve_defaults: Optional[KnowledgeBaseRetrieveDefaults]

        @overload
        def __init__(
                self, 
                *, 
                description: str, 
                knowledge_sources: list[KnowledgeBaseToolKnowledgeSourceReference], 
                name: str, 
                retrieval_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort] = ..., 
                retrieve_defaults: Optional[KnowledgeBaseRetrieveDefaults] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeBaseToolKnowledgeSourceReference(_Model):
        always_query_source: Optional[bool]
        fail_on_error: Optional[bool]
        filter_add_on: Optional[str]
        max_output_documents: Optional[int]
        name: str
        reranker_threshold: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                filter_add_on: Optional[str] = ..., 
                max_output_documents: Optional[int] = ..., 
                name: str, 
                reranker_threshold: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSource(_Model):
        description: Optional[str]
        e_tag: Optional[str]
        encryption_key: Optional[SearchResourceEncryptionKey]
        kind: str
        name: str
        results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                kind: str, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSourceContentExtractionMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MINIMAL = "minimal"
        STANDARD = "standard"


    class azure.search.documents.indexes.models.KnowledgeSourceFile(_Model):
        created_at: Optional[datetime]
        error_message: Optional[str]
        extraction_mode: Optional[Union[str, FileKnowledgeSourceExtractionMode]]
        file_id: Optional[str]
        file_name: Optional[str]
        file_size_bytes: Optional[int]
        last_updated_at: Optional[datetime]
        metadata: Optional[dict[str, str]]
        parsing_mode: Optional[Union[str, BlobIndexerParsingMode]]
        prefix: Optional[str]


    class azure.search.documents.indexes.models.KnowledgeSourceFileCapacity(_Model):
        max_file_count: int
        max_file_size_bytes: int
        remaining_file_count: int


    class azure.search.documents.indexes.models.KnowledgeSourceFileIngestionError(_Model):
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


    class azure.search.documents.indexes.models.KnowledgeSourceFileIngestionOperation(_Model):
        error: Optional[KnowledgeSourceFileIngestionError]
        id: str
        kind: Literal["knowledgeSourceFileIngestion"]
        result: Optional[KnowledgeSourceFile]
        status: Union[str, OperationState]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[KnowledgeSourceFileIngestionError] = ..., 
                id: str, 
                result: Optional[KnowledgeSourceFile] = ..., 
                status: Union[str, OperationState]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSourceGraphExtractionParameters(_Model):
        graph_name: str
        grounding: Optional[KnowledgeSourceGraphGrounding]
        ontology: Optional[KnowledgeSourceGraphOntology]
        page_degree_of_parallelism: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                graph_name: str, 
                grounding: Optional[KnowledgeSourceGraphGrounding] = ..., 
                ontology: Optional[KnowledgeSourceGraphOntology] = ..., 
                page_degree_of_parallelism: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSourceGraphGrounding(_Model):
        index: Optional[KnowledgeSourceGraphGroundingIndex]
        kind: Optional[Union[str, KnowledgeSourceGraphGroundingSourceKind]]

        @overload
        def __init__(
                self, 
                *, 
                index: Optional[KnowledgeSourceGraphGroundingIndex] = ..., 
                kind: Optional[Union[str, KnowledgeSourceGraphGroundingSourceKind]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSourceGraphGroundingIndex(_Model):
        index_name: str
        vector_field_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                index_name: str, 
                vector_field_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSourceGraphGroundingSourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SEARCH_INDEX = "searchIndex"


    class azure.search.documents.indexes.models.KnowledgeSourceGraphOntology(_Model):
        kind: Union[str, KnowledgeSourceGraphOntologySourceKind]
        name: Optional[str]
        value: str

        @overload
        def __init__(
                self, 
                *, 
                kind: Union[str, KnowledgeSourceGraphOntologySourceKind], 
                name: Optional[str] = ..., 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSourceGraphOntologySourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INLINE = "inline"


    class azure.search.documents.indexes.models.KnowledgeSourceIngestionPermissionOption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GROUP_IDS = "groupIds"
        ONE_LAKE_LAKEHOUSE_ID = "oneLakeLakehouseId"
        ONE_LAKE_PARENT_FOLDERS = "oneLakeParentFolders"
        RBAC_SCOPE = "rbacScope"
        SENSITIVITY_LABELS = "sensitivityLabels"
        USER_IDS = "userIds"


    class azure.search.documents.indexes.models.KnowledgeSourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_BLOB = "azureBlob"
        FABRIC_DATA_AGENT = "fabricDataAgent"
        FABRIC_ONTOLOGY = "fabricOntology"
        FILE = "file"
        INDEXED_ONELAKE = "indexedOneLake"
        INDEXED_SHARE_POINT = "indexedSharePoint"
        INDEXED_SQL = "indexedSql"
        MCP_SERVER = "mcpServer"
        REMOTE_SHARE_POINT = "remoteSharePoint"
        SEARCH_INDEX = "searchIndex"
        WEB = "web"
        WORK_IQ = "workIQ"


    class azure.search.documents.indexes.models.KnowledgeSourceReference(_Model):
        enable_freshness: Optional[bool]
        enable_image_serving: Optional[bool]
        name: str

        @overload
        def __init__(
                self, 
                *, 
                enable_freshness: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.KnowledgeSourceResultsProcessing(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NONE = "none"
        RERANK = "rerank"


    class azure.search.documents.indexes.models.KnowledgeSourceSynchronizationStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE = "active"
        CREATING = "creating"
        DELETING = "deleting"


    class azure.search.documents.indexes.models.LanguageDetectionSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.LanguageDetectionSkill'):
        context: str
        default_country_hint: Optional[str]
        description: str
        inputs: list[InputFieldMappingEntry]
        model_version: Optional[str]
        name: str
        odata_type: Literal["#LanguageDetectionSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_country_hint: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                model_version: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.LengthTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.LengthTokenFilter'):
        max_length: Optional[int]
        min_length: Optional[int]
        name: str
        odata_type: Literal["#LengthTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                max_length: Optional[int] = ..., 
                min_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.LexicalAnalyzer(_Model):
        name: str
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.LexicalAnalyzerName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AR_LUCENE = "ar.lucene"
        AR_MICROSOFT = "ar.microsoft"
        BG_LUCENE = "bg.lucene"
        BG_MICROSOFT = "bg.microsoft"
        BN_MICROSOFT = "bn.microsoft"
        CA_LUCENE = "ca.lucene"
        CA_MICROSOFT = "ca.microsoft"
        CS_LUCENE = "cs.lucene"
        CS_MICROSOFT = "cs.microsoft"
        DA_LUCENE = "da.lucene"
        DA_MICROSOFT = "da.microsoft"
        DE_LUCENE = "de.lucene"
        DE_MICROSOFT = "de.microsoft"
        EL_LUCENE = "el.lucene"
        EL_MICROSOFT = "el.microsoft"
        EN_LUCENE = "en.lucene"
        EN_MICROSOFT = "en.microsoft"
        ES_LUCENE = "es.lucene"
        ES_MICROSOFT = "es.microsoft"
        ET_MICROSOFT = "et.microsoft"
        EU_LUCENE = "eu.lucene"
        FA_LUCENE = "fa.lucene"
        FI_LUCENE = "fi.lucene"
        FI_MICROSOFT = "fi.microsoft"
        FR_LUCENE = "fr.lucene"
        FR_MICROSOFT = "fr.microsoft"
        GA_LUCENE = "ga.lucene"
        GL_LUCENE = "gl.lucene"
        GU_MICROSOFT = "gu.microsoft"
        HE_MICROSOFT = "he.microsoft"
        HI_LUCENE = "hi.lucene"
        HI_MICROSOFT = "hi.microsoft"
        HR_MICROSOFT = "hr.microsoft"
        HU_LUCENE = "hu.lucene"
        HU_MICROSOFT = "hu.microsoft"
        HY_LUCENE = "hy.lucene"
        ID_LUCENE = "id.lucene"
        ID_MICROSOFT = "id.microsoft"
        IS_MICROSOFT = "is.microsoft"
        IT_LUCENE = "it.lucene"
        IT_MICROSOFT = "it.microsoft"
        JA_LUCENE = "ja.lucene"
        JA_MICROSOFT = "ja.microsoft"
        KEYWORD = "keyword"
        KN_MICROSOFT = "kn.microsoft"
        KO_LUCENE = "ko.lucene"
        KO_MICROSOFT = "ko.microsoft"
        LT_MICROSOFT = "lt.microsoft"
        LV_LUCENE = "lv.lucene"
        LV_MICROSOFT = "lv.microsoft"
        ML_MICROSOFT = "ml.microsoft"
        MR_MICROSOFT = "mr.microsoft"
        MS_MICROSOFT = "ms.microsoft"
        NB_MICROSOFT = "nb.microsoft"
        NL_LUCENE = "nl.lucene"
        NL_MICROSOFT = "nl.microsoft"
        NO_LUCENE = "no.lucene"
        PATTERN = "pattern"
        PA_MICROSOFT = "pa.microsoft"
        PL_LUCENE = "pl.lucene"
        PL_MICROSOFT = "pl.microsoft"
        PT_BR_LUCENE = "pt-BR.lucene"
        PT_BR_MICROSOFT = "pt-BR.microsoft"
        PT_PT_LUCENE = "pt-PT.lucene"
        PT_PT_MICROSOFT = "pt-PT.microsoft"
        RO_LUCENE = "ro.lucene"
        RO_MICROSOFT = "ro.microsoft"
        RU_LUCENE = "ru.lucene"
        RU_MICROSOFT = "ru.microsoft"
        SIMPLE = "simple"
        SK_MICROSOFT = "sk.microsoft"
        SL_MICROSOFT = "sl.microsoft"
        SR_CYRILLIC_MICROSOFT = "sr-cyrillic.microsoft"
        SR_LATIN_MICROSOFT = "sr-latin.microsoft"
        STANDARD_ASCII_FOLDING_LUCENE = "standardasciifolding.lucene"
        STANDARD_LUCENE = "standard.lucene"
        STOP = "stop"
        SV_LUCENE = "sv.lucene"
        SV_MICROSOFT = "sv.microsoft"
        TA_MICROSOFT = "ta.microsoft"
        TE_MICROSOFT = "te.microsoft"
        TH_LUCENE = "th.lucene"
        TH_MICROSOFT = "th.microsoft"
        TR_LUCENE = "tr.lucene"
        TR_MICROSOFT = "tr.microsoft"
        UK_MICROSOFT = "uk.microsoft"
        UR_MICROSOFT = "ur.microsoft"
        VI_MICROSOFT = "vi.microsoft"
        WHITESPACE = "whitespace"
        ZH_HANS_LUCENE = "zh-Hans.lucene"
        ZH_HANS_MICROSOFT = "zh-Hans.microsoft"
        ZH_HANT_LUCENE = "zh-Hant.lucene"
        ZH_HANT_MICROSOFT = "zh-Hant.microsoft"


    class azure.search.documents.indexes.models.LexicalNormalizer(_Model):
        name: str
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.LexicalNormalizerName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASCII_FOLDING = "asciifolding"
        ELISION = "elision"
        LOWERCASE = "lowercase"
        STANDARD = "standard"
        UPPERCASE = "uppercase"


    class azure.search.documents.indexes.models.LexicalTokenizer(_Model):
        name: str
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.LexicalTokenizerName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLASSIC = "classic"
        EDGE_N_GRAM = "edgeNGram"
        KEYWORD = "keyword_v2"
        LETTER = "letter"
        LOWERCASE = "lowercase"
        MICROSOFT_LANGUAGE_STEMMING_TOKENIZER = "microsoft_language_stemming_tokenizer"
        MICROSOFT_LANGUAGE_TOKENIZER = "microsoft_language_tokenizer"
        N_GRAM = "nGram"
        PATH_HIERARCHY = "path_hierarchy_v2"
        PATTERN = "pattern"
        STANDARD = "standard_v2"
        UAX_URL_EMAIL = "uax_url_email"
        WHITESPACE = "whitespace"


    class azure.search.documents.indexes.models.LimitTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.LimitTokenFilter'):
        consume_all_tokens: Optional[bool]
        max_token_count: Optional[int]
        name: str
        odata_type: Literal["#LimitTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                consume_all_tokens: Optional[bool] = ..., 
                max_token_count: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ListingSearchType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREFIX = "prefix"


    class azure.search.documents.indexes.models.LuceneStandardAnalyzer(LexicalAnalyzer, discriminator='#Microsoft.Azure.Search.StandardAnalyzer'):
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#StandardAnalyzer"]
        stopwords: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                max_token_length: Optional[int] = ..., 
                name: str, 
                stopwords: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.LuceneStandardTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.StandardTokenizer'):
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#StandardTokenizer"]

        @overload
        def __init__(
                self, 
                *, 
                max_token_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.LuceneStandardTokenizerV2(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.StandardTokenizerV2'):
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#StandardTokenizerV2"]

        @overload
        def __init__(
                self, 
                *, 
                max_token_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MagnitudeScoringFunction(_MagnitudeScoringFunction, ScoringFunction, discriminator='magnitude'):
        type: Literal["magnitude"]

        @overload
        def __init__(
                self, 
                *, 
                boost: float, 
                field_name: str, 
                interpolation: Optional[Union[str, ScoringFunctionInterpolation]] = ..., 
                parameters: MagnitudeScoringParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MagnitudeScoringParameters(_Model):
        boosting_range_end: float
        boosting_range_start: float
        should_boost_beyond_range_by_constant: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                boosting_range_end: float, 
                boosting_range_start: float, 
                should_boost_beyond_range_by_constant: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MappingCharFilter(CharFilter, discriminator='#Microsoft.Azure.Search.MappingCharFilter'):
        mappings: list[str]
        name: str
        odata_type: Literal["#MappingCharFilter"]

        @overload
        def __init__(
                self, 
                *, 
                mappings: list[str], 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MarkdownHeaderDepth(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        H1 = "h1"
        H2 = "h2"
        H3 = "h3"
        H4 = "h4"
        H5 = "h5"
        H6 = "h6"


    class azure.search.documents.indexes.models.MarkdownParsingSubmode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ONE_TO_MANY = "oneToMany"
        ONE_TO_ONE = "oneToOne"


    class azure.search.documents.indexes.models.McpServerAuthentication(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerAuthenticationKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FOUNDRY_CONNECTION = "foundryConnection"
        STORED_HEADERS = "storedHeaders"


    class azure.search.documents.indexes.models.McpServerAutoOutputParsing(McpServerOutputParsing, discriminator='auto'):
        kind: Literal[McpServerOutputParsingKind.AUTO]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerFoundryConnectionAuthentication(McpServerAuthentication, discriminator='foundryConnection'):
        foundry_connection_parameters: McpServerFoundryConnectionParameters
        kind: Literal[McpServerAuthenticationKind.FOUNDRY_CONNECTION]

        @overload
        def __init__(
                self, 
                *, 
                foundry_connection_parameters: McpServerFoundryConnectionParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerFoundryConnectionParameters(_Model):
        connection_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                connection_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerHeaders(_Model):


    class azure.search.documents.indexes.models.McpServerJsonOutputParsing(McpServerOutputParsing, discriminator='json'):
        json_parameters: McpServerOutputParsingJsonParameters
        kind: Literal[McpServerOutputParsingKind.JSON]

        @overload
        def __init__(
                self, 
                *, 
                json_parameters: McpServerOutputParsingJsonParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerKnowledgeSource(KnowledgeSource, discriminator='mcpServer'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.MCP_SERVER]
        mcp_server_parameters: McpServerKnowledgeSourceParameters
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                mcp_server_parameters: McpServerKnowledgeSourceParameters, 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerKnowledgeSourceParameters(_Model):
        authentication: Optional[McpServerAuthentication]
        server_url: str
        tools: list[McpServerTool]

        @overload
        def __init__(
                self, 
                *, 
                authentication: Optional[McpServerAuthentication] = ..., 
                server_url: str, 
                tools: list[McpServerTool]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerNoneOutputParsing(McpServerOutputParsing, discriminator='none'):
        kind: Literal[McpServerOutputParsingKind.NONE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerOutputParsing(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerOutputParsingJsonParameters(_Model):
        documents_path: str
        include_context: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                documents_path: str, 
                include_context: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerOutputParsingKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        JSON = "json"
        NONE = "none"
        SPLIT = "split"


    class azure.search.documents.indexes.models.McpServerOutputParsingSplitParameters(_Model):
        default_language_code: Optional[Union[str, SplitSkillLanguage]]
        maximum_page_length: Optional[int]
        maximum_pages_to_take: Optional[int]
        page_overlap_length: Optional[int]
        text_split_mode: Optional[Union[str, TextSplitMode]]

        @overload
        def __init__(
                self, 
                *, 
                default_language_code: Optional[Union[str, SplitSkillLanguage]] = ..., 
                maximum_page_length: Optional[int] = ..., 
                maximum_pages_to_take: Optional[int] = ..., 
                page_overlap_length: Optional[int] = ..., 
                text_split_mode: Optional[Union[str, TextSplitMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerSplitOutputParsing(McpServerOutputParsing, discriminator='split'):
        kind: Literal[McpServerOutputParsingKind.SPLIT]
        split_parameters: Optional[McpServerOutputParsingSplitParameters]

        @overload
        def __init__(
                self, 
                *, 
                split_parameters: Optional[McpServerOutputParsingSplitParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerStoredHeadersAuthentication(McpServerAuthentication, discriminator='storedHeaders'):
        kind: Literal[McpServerAuthenticationKind.STORED_HEADERS]
        stored_headers_parameters: McpServerStoredHeadersParameters

        @overload
        def __init__(
                self, 
                *, 
                stored_headers_parameters: McpServerStoredHeadersParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerStoredHeadersParameters(_Model):
        headers: Optional[McpServerHeaders]

        @overload
        def __init__(
                self, 
                *, 
                headers: Optional[McpServerHeaders] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.McpServerTool(_Model):
        max_output_tokens: Optional[int]
        name: Optional[str]
        output_parsing: Optional[McpServerOutputParsing]
        results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]]

        @overload
        def __init__(
                self, 
                *, 
                max_output_tokens: Optional[int] = ..., 
                name: Optional[str] = ..., 
                output_parsing: Optional[McpServerOutputParsing] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MergeSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.MergeSkill'):
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        insert_post_tag: Optional[str]
        insert_pre_tag: Optional[str]
        name: str
        odata_type: Literal["#MergeSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                insert_post_tag: Optional[str] = ..., 
                insert_pre_tag: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MicrosoftLanguageStemmingTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.MicrosoftLanguageStemmingTokenizer'):
        is_search_tokenizer: Optional[bool]
        language: Optional[Union[str, MicrosoftStemmingTokenizerLanguage]]
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#MicrosoftLanguageStemmingTokenizer"]

        @overload
        def __init__(
                self, 
                *, 
                is_search_tokenizer: Optional[bool] = ..., 
                language: Optional[Union[str, MicrosoftStemmingTokenizerLanguage]] = ..., 
                max_token_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MicrosoftLanguageTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.MicrosoftLanguageTokenizer'):
        is_search_tokenizer: Optional[bool]
        language: Optional[Union[str, MicrosoftTokenizerLanguage]]
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#MicrosoftLanguageTokenizer"]

        @overload
        def __init__(
                self, 
                *, 
                is_search_tokenizer: Optional[bool] = ..., 
                language: Optional[Union[str, MicrosoftTokenizerLanguage]] = ..., 
                max_token_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.MicrosoftStemmingTokenizerLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ARABIC = "arabic"
        BANGLA = "bangla"
        BULGARIAN = "bulgarian"
        CATALAN = "catalan"
        CROATIAN = "croatian"
        CZECH = "czech"
        DANISH = "danish"
        DUTCH = "dutch"
        ENGLISH = "english"
        ESTONIAN = "estonian"
        FINNISH = "finnish"
        FRENCH = "french"
        GERMAN = "german"
        GREEK = "greek"
        GUJARATI = "gujarati"
        HEBREW = "hebrew"
        HINDI = "hindi"
        HUNGARIAN = "hungarian"
        ICELANDIC = "icelandic"
        INDONESIAN = "indonesian"
        ITALIAN = "italian"
        KANNADA = "kannada"
        LATVIAN = "latvian"
        LITHUANIAN = "lithuanian"
        MALAY = "malay"
        MALAYALAM = "malayalam"
        MARATHI = "marathi"
        NORWEGIAN_BOKMAAL = "norwegianBokmaal"
        POLISH = "polish"
        PORTUGUESE = "portuguese"
        PORTUGUESE_BRAZILIAN = "portugueseBrazilian"
        PUNJABI = "punjabi"
        ROMANIAN = "romanian"
        RUSSIAN = "russian"
        SERBIAN_CYRILLIC = "serbianCyrillic"
        SERBIAN_LATIN = "serbianLatin"
        SLOVAK = "slovak"
        SLOVENIAN = "slovenian"
        SPANISH = "spanish"
        SWEDISH = "swedish"
        TAMIL = "tamil"
        TELUGU = "telugu"
        TURKISH = "turkish"
        UKRAINIAN = "ukrainian"
        URDU = "urdu"


    class azure.search.documents.indexes.models.MicrosoftTokenizerLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BANGLA = "bangla"
        BULGARIAN = "bulgarian"
        CATALAN = "catalan"
        CHINESE_SIMPLIFIED = "chineseSimplified"
        CHINESE_TRADITIONAL = "chineseTraditional"
        CROATIAN = "croatian"
        CZECH = "czech"
        DANISH = "danish"
        DUTCH = "dutch"
        ENGLISH = "english"
        FRENCH = "french"
        GERMAN = "german"
        GREEK = "greek"
        GUJARATI = "gujarati"
        HINDI = "hindi"
        ICELANDIC = "icelandic"
        INDONESIAN = "indonesian"
        ITALIAN = "italian"
        JAPANESE = "japanese"
        KANNADA = "kannada"
        KOREAN = "korean"
        MALAY = "malay"
        MALAYALAM = "malayalam"
        MARATHI = "marathi"
        NORWEGIAN_BOKMAAL = "norwegianBokmaal"
        POLISH = "polish"
        PORTUGUESE = "portuguese"
        PORTUGUESE_BRAZILIAN = "portugueseBrazilian"
        PUNJABI = "punjabi"
        ROMANIAN = "romanian"
        RUSSIAN = "russian"
        SERBIAN_CYRILLIC = "serbianCyrillic"
        SERBIAN_LATIN = "serbianLatin"
        SLOVENIAN = "slovenian"
        SPANISH = "spanish"
        SWEDISH = "swedish"
        TAMIL = "tamil"
        TELUGU = "telugu"
        THAI = "thai"
        UKRAINIAN = "ukrainian"
        URDU = "urdu"
        VIETNAMESE = "vietnamese"


    class azure.search.documents.indexes.models.NGramTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.NGramTokenFilter'):
        max_gram: Optional[int]
        min_gram: Optional[int]
        name: str
        odata_type: Literal["#NGramTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                max_gram: Optional[int] = ..., 
                min_gram: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.NGramTokenFilterV2(TokenFilter, discriminator='#Microsoft.Azure.Search.NGramTokenFilterV2'):
        max_gram: Optional[int]
        min_gram: Optional[int]
        name: str
        odata_type: Literal["#NGramTokenFilterV2"]

        @overload
        def __init__(
                self, 
                *, 
                max_gram: Optional[int] = ..., 
                min_gram: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.NGramTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.NGramTokenizer'):
        max_gram: Optional[int]
        min_gram: Optional[int]
        name: str
        odata_type: Literal["#NGramTokenizer"]
        token_chars: Optional[list[Union[str, TokenCharacterKind]]]

        @overload
        def __init__(
                self, 
                *, 
                max_gram: Optional[int] = ..., 
                min_gram: Optional[int] = ..., 
                name: str, 
                token_chars: Optional[list[Union[str, TokenCharacterKind]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.NativeBlobSoftDeleteDeletionDetectionPolicy(DataDeletionDetectionPolicy, discriminator='#Microsoft.Azure.Search.NativeBlobSoftDeleteDeletionDetectionPolicy'):
        odata_type: Literal["#NativeBlobSoftDeleteDeletionDetectionPolicy"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.OcrLineEnding(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CARRIAGE_RETURN = "carriageReturn"
        CARRIAGE_RETURN_LINE_FEED = "carriageReturnLineFeed"
        LINE_FEED = "lineFeed"
        SPACE = "space"


    class azure.search.documents.indexes.models.OcrSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Vision.OcrSkill'):
        context: str
        default_language_code: Optional[Union[str, OcrSkillLanguage]]
        description: str
        inputs: list[InputFieldMappingEntry]
        line_ending: Optional[Union[str, OcrLineEnding]]
        name: str
        odata_type: Literal["#OcrSkill"]
        outputs: list[OutputFieldMappingEntry]
        should_detect_orientation: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_language_code: Optional[Union[str, OcrSkillLanguage]] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                line_ending: Optional[Union[str, OcrLineEnding]] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                should_detect_orientation: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.OcrSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AF = "af"
        ANP = "anp"
        AR = "ar"
        AST = "ast"
        AWA = "awa"
        AZ = "az"
        BE = "be"
        BE_CYRL = "be-cyrl"
        BE_LATN = "be-latn"
        BFY = "bfy"
        BFZ = "bfz"
        BG = "bg"
        BGC = "bgc"
        BHO = "bho"
        BI = "bi"
        BNS = "bns"
        BR = "br"
        BRA = "bra"
        BRX = "brx"
        BS = "bs"
        BUA = "bua"
        CA = "ca"
        CEB = "ceb"
        CH = "ch"
        CNR_CYRL = "cnr-cyrl"
        CNR_LATN = "cnr-latn"
        CO = "co"
        CRH = "crh"
        CS = "cs"
        CSB = "csb"
        CY = "cy"
        DA = "da"
        DE = "de"
        DHI = "dhi"
        DOI = "doi"
        DSB = "dsb"
        EL = "el"
        EN = "en"
        ES = "es"
        ET = "et"
        EU = "eu"
        FA = "fa"
        FI = "fi"
        FIL = "fil"
        FJ = "fj"
        FO = "fo"
        FR = "fr"
        FUR = "fur"
        FY = "fy"
        GA = "ga"
        GAG = "gag"
        GD = "gd"
        GIL = "gil"
        GL = "gl"
        GON = "gon"
        GV = "gv"
        GVR = "gvr"
        HAW = "haw"
        HI = "hi"
        HLB = "hlb"
        HNE = "hne"
        HNI = "hni"
        HOC = "hoc"
        HR = "hr"
        HSB = "hsb"
        HT = "ht"
        HU = "hu"
        IA = "ia"
        ID = "id"
        IS = "is"
        IT = "it"
        IU = "iu"
        JA = "ja"
        JNS = "Jns"
        JV = "jv"
        KAA = "kaa"
        KAA_CYRL = "kaa-cyrl"
        KAC = "kac"
        KEA = "kea"
        KFQ = "kfq"
        KHA = "kha"
        KK_CYRL = "kk-cyrl"
        KK_LATN = "kk-latn"
        KL = "kl"
        KLR = "klr"
        KMJ = "kmj"
        KO = "ko"
        KOS = "kos"
        KPY = "kpy"
        KRC = "krc"
        KRU = "kru"
        KSH = "ksh"
        KUM = "kum"
        KU_ARAB = "ku-arab"
        KU_LATN = "ku-latn"
        KW = "kw"
        KY = "ky"
        LA = "la"
        LB = "lb"
        LKT = "lkt"
        LT = "lt"
        MI = "mi"
        MN = "mn"
        MR = "mr"
        MS = "ms"
        MT = "mt"
        MWW = "mww"
        MYV = "myv"
        NAP = "nap"
        NB = "nb"
        NE = "ne"
        NIU = "niu"
        NL = "nl"
        NO = "no"
        NOG = "nog"
        OC = "oc"
        OS = "os"
        PA = "pa"
        PL = "pl"
        PRS = "prs"
        PS = "ps"
        PT = "pt"
        QUC = "quc"
        RAB = "rab"
        RM = "rm"
        RO = "ro"
        RU = "ru"
        SA = "sa"
        SAT = "sat"
        SCK = "sck"
        SCO = "sco"
        SK = "sk"
        SL = "sl"
        SM = "sm"
        SMA = "sma"
        SME = "sme"
        SMJ = "smj"
        SMN = "smn"
        SMS = "sms"
        SO = "so"
        SQ = "sq"
        SR = "sr"
        SRX = "srx"
        SR_CYRL = "sr-Cyrl"
        SR_LATN = "sr-Latn"
        SV = "sv"
        SW = "sw"
        TET = "tet"
        TG = "tg"
        THF = "thf"
        TK = "tk"
        TO = "to"
        TR = "tr"
        TT = "tt"
        TYV = "tyv"
        UG = "ug"
        UNK = "unk"
        UR = "ur"
        UZ = "uz"
        UZ_ARAB = "uz-arab"
        UZ_CYRL = "uz-cyrl"
        VO = "vo"
        WAE = "wae"
        XNR = "xnr"
        XSR = "xsr"
        YUA = "yua"
        ZA = "za"
        ZH_HANS = "zh-Hans"
        ZH_HANT = "zh-Hant"
        ZU = "zu"


    class azure.search.documents.indexes.models.OneLakeSecuritySource(_Model):
        fabric_workspace_id: str
        lakehouse_id: str

        @overload
        def __init__(
                self, 
                *, 
                fabric_workspace_id: str, 
                lakehouse_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.OpenAICompatibleVectorizer(VectorSearchVectorizer, discriminator='openAICompatible'):
        kind: Literal[VectorSearchVectorizerKind.OPEN_AI_COMPATIBLE]
        open_ai_compatible_parameters: OpenAICompatibleVectorizerParameters
        vectorizer_name: str

        @overload
        def __init__(
                self, 
                *, 
                open_ai_compatible_parameters: OpenAICompatibleVectorizerParameters, 
                vectorizer_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.OpenAICompatibleVectorizerParameters(_Model):
        auth_identity: Optional[SearchIndexerDataIdentity]
        dimensions: Optional[int]
        headers: Optional[dict[str, str]]
        managed_identity_audience: Optional[str]
        model_name: Union[str, AzureOpenAIModelName]
        uri: str

        @overload
        def __init__(
                self, 
                *, 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                dimensions: Optional[int] = ..., 
                headers: Optional[dict[str, str]] = ..., 
                managed_identity_audience: Optional[str] = ..., 
                model_name: Union[str, AzureOpenAIModelName], 
                uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.OutputFieldMappingEntry(_Model):
        name: str
        target_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                target_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PIIDetectionSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.PIIDetectionSkill'):
        context: str
        default_language_code: Optional[str]
        description: str
        domain: Optional[str]
        inputs: list[InputFieldMappingEntry]
        mask: Optional[str]
        masking_mode: Optional[Union[str, PIIDetectionSkillMaskingMode]]
        minimum_precision: Optional[float]
        model_version: Optional[str]
        name: str
        odata_type: Literal["#PIIDetectionSkill"]
        outputs: list[OutputFieldMappingEntry]
        pii_categories: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_language_code: Optional[str] = ..., 
                description: Optional[str] = ..., 
                domain: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                mask: Optional[str] = ..., 
                masking_mode: Optional[Union[str, PIIDetectionSkillMaskingMode]] = ..., 
                minimum_precision: Optional[float] = ..., 
                model_version: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                pii_categories: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PIIDetectionSkillMaskingMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NONE = "none"
        REPLACE = "replace"


    class azure.search.documents.indexes.models.PathHierarchyTokenizerV2(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.PathHierarchyTokenizerV2'):
        delimiter: Optional[str]
        max_token_length: Optional[int]
        name: str
        number_of_tokens_to_skip: Optional[int]
        odata_type: Literal["#PathHierarchyTokenizerV2"]
        replacement: Optional[str]
        reverse_token_order: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                delimiter: Optional[str] = ..., 
                max_token_length: Optional[int] = ..., 
                name: str, 
                number_of_tokens_to_skip: Optional[int] = ..., 
                replacement: Optional[str] = ..., 
                reverse_token_order: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PatternAnalyzer(LexicalAnalyzer, discriminator='#Microsoft.Azure.Search.PatternAnalyzer'):
        flags: Optional[list[Union[str, RegexFlags]]]
        lower_case_terms: Optional[bool]
        name: str
        odata_type: Literal["#PatternAnalyzer"]
        pattern: Optional[str]
        stopwords: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                flags: Optional[list[Union[str, RegexFlags]]] = ..., 
                lower_case_terms: Optional[bool] = ..., 
                name: str, 
                pattern: Optional[str] = ..., 
                stopwords: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PatternCaptureTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.PatternCaptureTokenFilter'):
        name: str
        odata_type: Literal["#PatternCaptureTokenFilter"]
        patterns: list[str]
        preserve_original: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                patterns: list[str], 
                preserve_original: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PatternReplaceCharFilter(CharFilter, discriminator='#Microsoft.Azure.Search.PatternReplaceCharFilter'):
        name: str
        odata_type: Literal["#PatternReplaceCharFilter"]
        pattern: str
        replacement: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                pattern: str, 
                replacement: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PatternReplaceTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.PatternReplaceTokenFilter'):
        name: str
        odata_type: Literal["#PatternReplaceTokenFilter"]
        pattern: str
        replacement: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                pattern: str, 
                replacement: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PatternTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.PatternTokenizer'):
        flags: Optional[list[Union[str, RegexFlags]]]
        group: Optional[int]
        name: str
        odata_type: Literal["#PatternTokenizer"]
        pattern: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                flags: Optional[list[Union[str, RegexFlags]]] = ..., 
                group: Optional[int] = ..., 
                name: str, 
                pattern: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.PermissionFilter(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GROUP_IDS = "groupIds"
        ONE_LAKE_LAKEHOUSE_ID = "oneLakeLakehouseId"
        ONE_LAKE_PARENT_FOLDERS = "oneLakeParentFolders"
        RBAC_SCOPE = "rbacScope"
        USER_IDS = "userIds"


    class azure.search.documents.indexes.models.PhoneticEncoder(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BEIDER_MORSE = "beiderMorse"
        CAVERPHONE1 = "caverphone1"
        CAVERPHONE2 = "caverphone2"
        COLOGNE = "cologne"
        DOUBLE_METAPHONE = "doubleMetaphone"
        HAASE_PHONETIK = "haasePhonetik"
        KOELNER_PHONETIK = "koelnerPhonetik"
        METAPHONE = "metaphone"
        NYSIIS = "nysiis"
        REFINED_SOUNDEX = "refinedSoundex"
        SOUNDEX = "soundex"


    class azure.search.documents.indexes.models.PhoneticTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.PhoneticTokenFilter'):
        encoder: Optional[Union[str, PhoneticEncoder]]
        name: str
        odata_type: Literal["#PhoneticTokenFilter"]
        replace_original_tokens: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                encoder: Optional[Union[str, PhoneticEncoder]] = ..., 
                name: str, 
                replace_original_tokens: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.RandomScoringFunction(_RandomScoringFunction, ScoringFunction, discriminator='random'):
        type: Literal["random"]

        @overload
        def __init__(
                self, 
                *, 
                interpolation: Optional[Union[str, ScoringFunctionInterpolation]] = ..., 
                parameters: Optional[RandomScoringParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.RandomScoringParameters(_Model):
        seed_parameter: str

        @overload
        def __init__(
                self, 
                *, 
                seed_parameter: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.RankingOrder(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BOOSTED_RERANKER_SCORE = "BoostedRerankerScore"
        RERANKER_SCORE = "RerankerScore"


    class azure.search.documents.indexes.models.RegexFlags(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANON_EQ = "CANON_EQ"
        CASE_INSENSITIVE = "CASE_INSENSITIVE"
        COMMENTS = "COMMENTS"
        DOT_ALL = "DOTALL"
        LITERAL = "LITERAL"
        MULTILINE = "MULTILINE"
        UNICODE_CASE = "UNICODE_CASE"
        UNIX_LINES = "UNIX_LINES"


    class azure.search.documents.indexes.models.RemoteSharePointKnowledgeSource(KnowledgeSource, discriminator='remoteSharePoint'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.REMOTE_SHARE_POINT]
        name: str
        remote_share_point_parameters: Optional[RemoteSharePointKnowledgeSourceParameters]
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                name: str, 
                remote_share_point_parameters: Optional[RemoteSharePointKnowledgeSourceParameters] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.RemoteSharePointKnowledgeSourceParameters(_Model):
        container_type_id: Optional[str]
        filter_expression: Optional[str]
        resource_metadata: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                container_type_id: Optional[str] = ..., 
                filter_expression: Optional[str] = ..., 
                resource_metadata: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.RescoringOptions(_Model):
        default_oversampling: Optional[float]
        enable_rescoring: Optional[bool]
        rescore_storage_method: Optional[Union[str, VectorSearchCompressionRescoreStorageMethod]]

        @overload
        def __init__(
                self, 
                *, 
                default_oversampling: Optional[float] = ..., 
                enable_rescoring: Optional[bool] = ..., 
                rescore_storage_method: Optional[Union[str, VectorSearchCompressionRescoreStorageMethod]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ResourceCounter(_Model):
        quota: Optional[int]
        usage: int

        @overload
        def __init__(
                self, 
                *, 
                quota: Optional[int] = ..., 
                usage: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ScalarQuantizationCompression(VectorSearchCompression, discriminator='scalarQuantization'):
        compression_name: str
        kind: Literal[VectorSearchCompressionKind.SCALAR_QUANTIZATION]
        parameters: Optional[ScalarQuantizationParameters]
        rescoring_options: RescoringOptions
        truncation_dimension: int

        @overload
        def __init__(
                self, 
                *, 
                compression_name: str, 
                parameters: Optional[ScalarQuantizationParameters] = ..., 
                rescoring_options: Optional[RescoringOptions] = ..., 
                truncation_dimension: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ScalarQuantizationParameters(_Model):
        quantized_data_type: Optional[Union[str, VectorSearchCompressionTarget]]

        @overload
        def __init__(
                self, 
                *, 
                quantized_data_type: Optional[Union[str, VectorSearchCompressionTarget]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ScoringFunction(_ScoringFunction):
        boost: float
        field_name: str
        type: str

        @overload
        def __init__(
                self, 
                *, 
                boost: float, 
                field_name: str, 
                interpolation: Optional[Union[str, ScoringFunctionInterpolation]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ScoringFunctionAggregation(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVERAGE = "average"
        FIRST_MATCHING = "firstMatching"
        MAXIMUM = "maximum"
        MINIMUM = "minimum"
        PRODUCT = "product"
        SUM = "sum"


    class azure.search.documents.indexes.models.ScoringFunctionInterpolation(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONSTANT = "constant"
        LINEAR = "linear"
        LOGARITHMIC = "logarithmic"
        QUADRATIC = "quadratic"


    class azure.search.documents.indexes.models.ScoringProfile(_Model):
        function_aggregation: Optional[Union[str, ScoringFunctionAggregation]]
        functions: Optional[list[ScoringFunction]]
        name: str
        text_weights: Optional[TextWeights]

        @overload
        def __init__(
                self, 
                *, 
                function_aggregation: Optional[Union[str, ScoringFunctionAggregation]] = ..., 
                functions: Optional[list[ScoringFunction]] = ..., 
                name: str, 
                text_weights: Optional[TextWeights] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchAlias(_Model):
        e_tag: Optional[str]
        indexes: list[str]
        name: str

        @overload
        def __init__(
                self, 
                *, 
                e_tag: Optional[str] = ..., 
                indexes: list[str], 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchField(_SearchField):
        property hidden: Optional[bool]

        def __init__(
                self, 
                *args: Any, 
                **kwargs: Any
            ) -> None: ...


    class azure.search.documents.indexes.models.SearchFieldDataType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BOOLEAN = "Edm.Boolean"
        BYTE = "Edm.Byte"
        COMPLEX = "Edm.ComplexType"
        DATE_TIME_OFFSET = "Edm.DateTimeOffset"
        DOUBLE = "Edm.Double"
        GEOGRAPHY_POINT = "Edm.GeographyPoint"
        HALF = "Edm.Half"
        INT16 = "Edm.Int16"
        INT32 = "Edm.Int32"
        INT64 = "Edm.Int64"
        SINGLE = "Edm.Single"
        STRING = "Edm.String"
        S_BYTE = "Edm.SByte"


    class azure.search.documents.indexes.models.SearchIndex(_Model):
        analyzers: Optional[list[LexicalAnalyzer]]
        char_filters: Optional[list[CharFilter]]
        cors_options: Optional[CorsOptions]
        default_scoring_profile: Optional[str]
        description: Optional[str]
        e_tag: Optional[str]
        encryption_key: Optional[SearchResourceEncryptionKey]
        fields: list[SearchField]
        graph_profile: Optional[GraphProfile]
        name: str
        normalizers: Optional[list[LexicalNormalizer]]
        one_lake_security_source: Optional[OneLakeSecuritySource]
        permission_filter_option: Optional[Union[str, SearchIndexPermissionFilterOption]]
        purview_enabled: Optional[bool]
        scoring_profiles: Optional[list[ScoringProfile]]
        semantic_search: Optional[SemanticSearch]
        share_point_connector_app_registration: Optional[SharePointConnectorAppRegistration]
        similarity: Optional[SimilarityAlgorithm]
        suggesters: Optional[list[SearchSuggester]]
        token_filters: Optional[list[TokenFilter]]
        tokenizers: Optional[list[LexicalTokenizer]]
        vector_search: Optional[VectorSearch]

        @overload
        def __init__(
                self, 
                *, 
                analyzers: Optional[list[LexicalAnalyzer]] = ..., 
                char_filters: Optional[list[CharFilter]] = ..., 
                cors_options: Optional[CorsOptions] = ..., 
                default_scoring_profile: Optional[str] = ..., 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                fields: list[SearchField], 
                graph_profile: Optional[GraphProfile] = ..., 
                name: str, 
                normalizers: Optional[list[LexicalNormalizer]] = ..., 
                one_lake_security_source: Optional[OneLakeSecuritySource] = ..., 
                permission_filter_option: Optional[Union[str, SearchIndexPermissionFilterOption]] = ..., 
                purview_enabled: Optional[bool] = ..., 
                scoring_profiles: Optional[list[ScoringProfile]] = ..., 
                semantic_search: Optional[SemanticSearch] = ..., 
                share_point_connector_app_registration: Optional[SharePointConnectorAppRegistration] = ..., 
                similarity: Optional[SimilarityAlgorithm] = ..., 
                suggesters: Optional[list[SearchSuggester]] = ..., 
                token_filters: Optional[list[TokenFilter]] = ..., 
                tokenizers: Optional[list[LexicalTokenizer]] = ..., 
                vector_search: Optional[VectorSearch] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexFieldReference(_Model):
        name: str

        @overload
        def __init__(
                self, 
                *, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSource(KnowledgeSource, discriminator='searchIndex'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.SEARCH_INDEX]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]
        search_index_parameters: SearchIndexKnowledgeSourceParameters

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ..., 
                search_index_parameters: SearchIndexKnowledgeSourceParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceBoost(_Model):
        boost_instructions: Optional[str]
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                boost_instructions: Optional[str] = ..., 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceBoostKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FIELD_VALUE = "fieldValue"
        MULTI_WORD_EXPRESSION = "multiWordExpression"


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceFieldValueBoost(SearchIndexKnowledgeSourceBoost, discriminator='fieldValue'):
        boost: float
        boost_instructions: str
        field: str
        field_values: Optional[list[str]]
        kind: Literal[SearchIndexKnowledgeSourceBoostKind.FIELD_VALUE]

        @overload
        def __init__(
                self, 
                *, 
                boost: float, 
                boost_instructions: Optional[str] = ..., 
                field: str, 
                field_values: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceFilterHint(_Model):
        auto_configuration: Optional[SearchIndexKnowledgeSourceFilterHintAutoConfiguration]
        field: str
        field_values: Optional[list[str]]
        filter_instructions: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                auto_configuration: Optional[SearchIndexKnowledgeSourceFilterHintAutoConfiguration] = ..., 
                field: str, 
                field_values: Optional[list[str]] = ..., 
                filter_instructions: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceFilterHintAutoConfiguration(_Model):
        cache_ttl: Optional[int]
        max_facet_value_count: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                cache_ttl: Optional[int] = ..., 
                max_facet_value_count: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceMultiWordExpressionBoost(SearchIndexKnowledgeSourceBoost, discriminator='multiWordExpression'):
        boost: float
        boost_instructions: str
        field_values: Optional[list[str]]
        kind: Literal[SearchIndexKnowledgeSourceBoostKind.MULTI_WORD_EXPRESSION]

        @overload
        def __init__(
                self, 
                *, 
                boost: float, 
                boost_instructions: Optional[str] = ..., 
                field_values: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceParameters(_Model):
        base_filter: Optional[str]
        query_hints: Optional[SearchIndexKnowledgeSourceQueryHints]
        search_fields: Optional[list[SearchIndexFieldReference]]
        search_index_name: str
        semantic_configuration_name: Optional[str]
        source_data_fields: Optional[list[SearchIndexFieldReference]]
        topic_graph: Optional[VectorQueryTopicGraph]

        @overload
        def __init__(
                self, 
                *, 
                base_filter: Optional[str] = ..., 
                query_hints: Optional[SearchIndexKnowledgeSourceQueryHints] = ..., 
                search_fields: Optional[list[SearchIndexFieldReference]] = ..., 
                search_index_name: str, 
                semantic_configuration_name: Optional[str] = ..., 
                source_data_fields: Optional[list[SearchIndexFieldReference]] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexKnowledgeSourceQueryHints(_Model):
        boosts: Optional[list[SearchIndexKnowledgeSourceBoost]]
        filters: Optional[list[SearchIndexKnowledgeSourceFilterHint]]

        @overload
        def __init__(
                self, 
                *, 
                boosts: Optional[list[SearchIndexKnowledgeSourceBoost]] = ..., 
                filters: Optional[list[SearchIndexKnowledgeSourceFilterHint]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexPermissionFilterOption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "disabled"
        ENABLED = "enabled"


    class azure.search.documents.indexes.models.SearchIndexer(_Model):
        cache: Optional[SearchIndexerCache]
        data_source_name: str
        description: Optional[str]
        e_tag: Optional[str]
        encryption_key: Optional[SearchResourceEncryptionKey]
        field_mappings: Optional[list[FieldMapping]]
        is_disabled: Optional[bool]
        name: str
        output_field_mappings: Optional[list[FieldMapping]]
        parameters: Optional[IndexingParameters]
        schedule: Optional[IndexingSchedule]
        skillset_name: Optional[str]
        target_index_name: str

        @overload
        def __init__(
                self, 
                *, 
                cache: Optional[SearchIndexerCache] = ..., 
                data_source_name: str, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                field_mappings: Optional[list[FieldMapping]] = ..., 
                is_disabled: Optional[bool] = ..., 
                name: str, 
                output_field_mappings: Optional[list[FieldMapping]] = ..., 
                parameters: Optional[IndexingParameters] = ..., 
                schedule: Optional[IndexingSchedule] = ..., 
                skillset_name: Optional[str] = ..., 
                target_index_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerCache(_Model):
        enable_reprocessing: Optional[bool]
        id: Optional[str]
        identity: Optional[SearchIndexerDataIdentity]
        storage_connection_string: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enable_reprocessing: Optional[bool] = ..., 
                id: Optional[str] = ..., 
                identity: Optional[SearchIndexerDataIdentity] = ..., 
                storage_connection_string: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerDataContainer(_Model):
        name: str
        query: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                query: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerDataIdentity(_Model):
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerDataNoneIdentity(SearchIndexerDataIdentity, discriminator='#Microsoft.Azure.Search.DataNoneIdentity'):
        odata_type: Literal["#DataNoneIdentity"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerDataSourceConnection(_SearchIndexerDataSourceConnection):

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                container: Union[SearchIndexerDataContainer, SearchIndexerDataContainer], 
                credentials: Union[DataSourceCredentials, DataSourceCredentials], 
                data_change_detection_policy: Optional[Union[DataChangeDetectionPolicy, DataChangeDetectionPolicy]] = ..., 
                data_deletion_detection_policy: Optional[Union[DataDeletionDetectionPolicy, DataDeletionDetectionPolicy]] = ..., 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[Union[SearchResourceEncryptionKey, SearchResourceEncryptionKey]] = ..., 
                identity: Optional[Union[SearchIndexerDataIdentity, SearchIndexerDataIdentity]] = ..., 
                indexer_permission_options: Optional[List[Union[str, IndexerPermissionOption]]] = ..., 
                name: str, 
                type: Union[str, SearchIndexerDataSourceType]
            ) -> None: ...

        @overload
        def __init__(
                self, 
                *, 
                connection_string: str, 
                container: Union[SearchIndexerDataContainer, SearchIndexerDataContainer], 
                data_change_detection_policy: Optional[Union[DataChangeDetectionPolicy, DataChangeDetectionPolicy]] = ..., 
                data_deletion_detection_policy: Optional[Union[DataDeletionDetectionPolicy, DataDeletionDetectionPolicy]] = ..., 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[Union[SearchResourceEncryptionKey, SearchResourceEncryptionKey]] = ..., 
                identity: Optional[Union[SearchIndexerDataIdentity, SearchIndexerDataIdentity]] = ..., 
                indexer_permission_options: Optional[List[Union[str, IndexerPermissionOption]]] = ..., 
                name: str, 
                type: Union[str, SearchIndexerDataSourceType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerDataSourceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADLS_GEN2 = "adlsgen2"
        AZURE_BLOB = "azureblob"
        AZURE_SQL = "azuresql"
        AZURE_TABLE = "azuretable"
        COSMOS_DB = "cosmosdb"
        MYSQL = "mysql"
        ONELAKE = "onelake"
        SHAREPOINT = "sharepoint"


    class azure.search.documents.indexes.models.SearchIndexerDataUserAssignedIdentity(SearchIndexerDataIdentity, discriminator='#Microsoft.Azure.Search.DataUserAssignedIdentity'):
        federated_identity_client_id: Optional[str]
        odata_type: Literal["#DataUserAssignedIdentity"]
        resource_id: str

        @overload
        def __init__(
                self, 
                *, 
                federated_identity_client_id: Optional[str] = ..., 
                resource_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerError(_Model):
        details: Optional[str]
        documentation_link: Optional[str]
        error_message: str
        key: Optional[str]
        name: Optional[str]
        status_code: int


    class azure.search.documents.indexes.models.SearchIndexerIndexProjection(_Model):
        parameters: Optional[SearchIndexerIndexProjectionsParameters]
        selectors: list[SearchIndexerIndexProjectionSelector]

        @overload
        def __init__(
                self, 
                *, 
                parameters: Optional[SearchIndexerIndexProjectionsParameters] = ..., 
                selectors: list[SearchIndexerIndexProjectionSelector]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerIndexProjectionSelector(_Model):
        mappings: list[InputFieldMappingEntry]
        parent_key_field_name: str
        source_context: str
        target_index_name: str

        @overload
        def __init__(
                self, 
                *, 
                mappings: list[InputFieldMappingEntry], 
                parent_key_field_name: str, 
                source_context: str, 
                target_index_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerIndexProjectionsParameters(_Model):
        projection_mode: Optional[Union[str, IndexProjectionMode]]

        @overload
        def __init__(
                self, 
                *, 
                projection_mode: Optional[Union[str, IndexProjectionMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStore(_Model):
        identity: Optional[SearchIndexerDataIdentity]
        parameters: Optional[SearchIndexerKnowledgeStoreParameters]
        projections: list[SearchIndexerKnowledgeStoreProjection]
        storage_connection_string: str

        @overload
        def __init__(
                self, 
                *, 
                identity: Optional[SearchIndexerDataIdentity] = ..., 
                parameters: Optional[SearchIndexerKnowledgeStoreParameters] = ..., 
                projections: list[SearchIndexerKnowledgeStoreProjection], 
                storage_connection_string: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStoreBlobProjectionSelector(SearchIndexerKnowledgeStoreProjectionSelector):
        generated_key_name: str
        inputs: list[InputFieldMappingEntry]
        reference_key_name: str
        source: str
        source_context: str
        storage_container: str

        @overload
        def __init__(
                self, 
                *, 
                generated_key_name: Optional[str] = ..., 
                inputs: Optional[list[InputFieldMappingEntry]] = ..., 
                reference_key_name: Optional[str] = ..., 
                source: Optional[str] = ..., 
                source_context: Optional[str] = ..., 
                storage_container: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStoreFileProjectionSelector(SearchIndexerKnowledgeStoreBlobProjectionSelector):
        generated_key_name: str
        inputs: list[InputFieldMappingEntry]
        reference_key_name: str
        source: str
        source_context: str
        storage_container: str

        @overload
        def __init__(
                self, 
                *, 
                generated_key_name: Optional[str] = ..., 
                inputs: Optional[list[InputFieldMappingEntry]] = ..., 
                reference_key_name: Optional[str] = ..., 
                source: Optional[str] = ..., 
                source_context: Optional[str] = ..., 
                storage_container: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStoreObjectProjectionSelector(SearchIndexerKnowledgeStoreBlobProjectionSelector):
        generated_key_name: str
        inputs: list[InputFieldMappingEntry]
        reference_key_name: str
        source: str
        source_context: str
        storage_container: str

        @overload
        def __init__(
                self, 
                *, 
                generated_key_name: Optional[str] = ..., 
                inputs: Optional[list[InputFieldMappingEntry]] = ..., 
                reference_key_name: Optional[str] = ..., 
                source: Optional[str] = ..., 
                source_context: Optional[str] = ..., 
                storage_container: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStoreParameters(_Model):
        synthesize_generated_key_name: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                synthesize_generated_key_name: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStoreProjection(_Model):
        files: Optional[list[SearchIndexerKnowledgeStoreFileProjectionSelector]]
        objects: Optional[list[SearchIndexerKnowledgeStoreObjectProjectionSelector]]
        tables: Optional[list[SearchIndexerKnowledgeStoreTableProjectionSelector]]

        @overload
        def __init__(
                self, 
                *, 
                files: Optional[list[SearchIndexerKnowledgeStoreFileProjectionSelector]] = ..., 
                objects: Optional[list[SearchIndexerKnowledgeStoreObjectProjectionSelector]] = ..., 
                tables: Optional[list[SearchIndexerKnowledgeStoreTableProjectionSelector]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStoreProjectionSelector(_Model):
        generated_key_name: Optional[str]
        inputs: Optional[list[InputFieldMappingEntry]]
        reference_key_name: Optional[str]
        source: Optional[str]
        source_context: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                generated_key_name: Optional[str] = ..., 
                inputs: Optional[list[InputFieldMappingEntry]] = ..., 
                reference_key_name: Optional[str] = ..., 
                source: Optional[str] = ..., 
                source_context: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerKnowledgeStoreTableProjectionSelector(SearchIndexerKnowledgeStoreProjectionSelector):
        generated_key_name: str
        inputs: list[InputFieldMappingEntry]
        reference_key_name: str
        source: str
        source_context: str
        table_name: str

        @overload
        def __init__(
                self, 
                *, 
                generated_key_name: str, 
                inputs: Optional[list[InputFieldMappingEntry]] = ..., 
                reference_key_name: Optional[str] = ..., 
                source: Optional[str] = ..., 
                source_context: Optional[str] = ..., 
                table_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerLimits(_Model):
        max_document_content_characters_to_extract: Optional[int]
        max_document_extraction_size: Optional[int]
        max_run_time: Optional[timedelta]


    class azure.search.documents.indexes.models.SearchIndexerSkill(_Model):
        context: Optional[str]
        description: Optional[str]
        inputs: list[InputFieldMappingEntry]
        name: Optional[str]
        odata_type: str
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                odata_type: str, 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerSkillset(_Model):
        cognitive_services_account: Optional[CognitiveServicesAccount]
        description: Optional[str]
        e_tag: Optional[str]
        encryption_key: Optional[SearchResourceEncryptionKey]
        index_projection: Optional[SearchIndexerIndexProjection]
        knowledge_store: Optional[SearchIndexerKnowledgeStore]
        name: str
        skills: list[SearchIndexerSkill]

        @overload
        def __init__(
                self, 
                *, 
                cognitive_services_account: Optional[CognitiveServicesAccount] = ..., 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                index_projection: Optional[SearchIndexerIndexProjection] = ..., 
                knowledge_store: Optional[SearchIndexerKnowledgeStore] = ..., 
                name: str, 
                skills: list[SearchIndexerSkill]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchIndexerStatus(_Model):
        current_state: Optional[IndexerCurrentState]
        execution_history: list[IndexerExecutionResult]
        last_result: Optional[IndexerExecutionResult]
        limits: SearchIndexerLimits
        name: str
        runtime: Optional[IndexerRuntime]
        status: Union[str, IndexerStatus]


    class azure.search.documents.indexes.models.SearchIndexerWarning(_Model):
        details: Optional[str]
        documentation_link: Optional[str]
        key: Optional[str]
        message: str
        name: Optional[str]


    class azure.search.documents.indexes.models.SearchResourceEncryptionKey(_SearchResourceEncryptionKey):

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                access_credentials: Optional[Union[AzureActiveDirectoryApplicationCredentials, AzureActiveDirectoryApplicationCredentials]] = ..., 
                application_id: Optional[str] = ..., 
                application_secret: Optional[str] = ..., 
                identity: Optional[Union[SearchIndexerDataIdentity, SearchIndexerDataIdentity]] = ..., 
                is_service_level_key: Optional[bool] = ..., 
                key_name: Optional[str] = ..., 
                key_version: Optional[str] = ..., 
                vault_uri: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.search.documents.indexes.models.SearchServiceCounters(_Model):
        alias_counter: ResourceCounter
        data_source_counter: ResourceCounter
        document_counter: ResourceCounter
        index_counter: ResourceCounter
        indexer_counter: ResourceCounter
        knowledge_base_counter: ResourceCounter
        knowledge_source_counter: ResourceCounter
        skillset_counter: ResourceCounter
        storage_size_counter: ResourceCounter
        synonym_map_counter: ResourceCounter
        vector_index_size_counter: ResourceCounter

        @overload
        def __init__(
                self, 
                *, 
                alias_counter: ResourceCounter, 
                data_source_counter: ResourceCounter, 
                document_counter: ResourceCounter, 
                index_counter: ResourceCounter, 
                indexer_counter: ResourceCounter, 
                knowledge_base_counter: ResourceCounter, 
                knowledge_source_counter: ResourceCounter, 
                skillset_counter: ResourceCounter, 
                storage_size_counter: ResourceCounter, 
                synonym_map_counter: ResourceCounter, 
                vector_index_size_counter: ResourceCounter
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchServiceLimits(_Model):
        max_complex_collection_fields_per_index: Optional[int]
        max_complex_objects_in_collections_per_document: Optional[int]
        max_cumulative_indexer_runtime_seconds: Optional[int]
        max_field_nesting_depth_per_index: Optional[int]
        max_fields_per_index: Optional[int]
        max_storage_per_index_in_bytes: Optional[int]
        max_vector_index_size_per_index_in_bytes: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_complex_collection_fields_per_index: Optional[int] = ..., 
                max_complex_objects_in_collections_per_document: Optional[int] = ..., 
                max_cumulative_indexer_runtime_seconds: Optional[int] = ..., 
                max_field_nesting_depth_per_index: Optional[int] = ..., 
                max_fields_per_index: Optional[int] = ..., 
                max_storage_per_index_in_bytes: Optional[int] = ..., 
                max_vector_index_size_per_index_in_bytes: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchServiceStatistics(_Model):
        counters: SearchServiceCounters
        indexers_runtime: Optional[ServiceIndexersRuntime]
        limits: SearchServiceLimits

        @overload
        def __init__(
                self, 
                *, 
                counters: SearchServiceCounters, 
                indexers_runtime: Optional[ServiceIndexersRuntime] = ..., 
                limits: SearchServiceLimits
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SearchSuggester(_Model):
        name: str
        search_mode: Literal["analyzingInfixMatching"]
        source_fields: list[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                source_fields: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SemanticConfiguration(_Model):
        flighting_opt_in: Optional[bool]
        name: str
        prioritized_fields: SemanticPrioritizedFields
        ranking_order: Optional[Union[str, RankingOrder]]

        @overload
        def __init__(
                self, 
                *, 
                flighting_opt_in: Optional[bool] = ..., 
                name: str, 
                prioritized_fields: SemanticPrioritizedFields, 
                ranking_order: Optional[Union[str, RankingOrder]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SemanticField(_Model):
        field_name: str

        @overload
        def __init__(
                self, 
                *, 
                field_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SemanticPrioritizedFields(_Model):
        content_fields: Optional[list[SemanticField]]
        keywords_fields: Optional[list[SemanticField]]
        title_field: Optional[SemanticField]

        @overload
        def __init__(
                self, 
                *, 
                content_fields: Optional[list[SemanticField]] = ..., 
                keywords_fields: Optional[list[SemanticField]] = ..., 
                title_field: Optional[SemanticField] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SemanticSearch(_Model):
        configurations: Optional[list[SemanticConfiguration]]
        default_configuration_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                configurations: Optional[list[SemanticConfiguration]] = ..., 
                default_configuration_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SentimentSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DA = "da"
        DE = "de"
        EL = "el"
        EN = "en"
        ES = "es"
        FI = "fi"
        FR = "fr"
        IT = "it"
        NL = "nl"
        NO = "no"
        PL = "pl"
        PT_PT = "pt-PT"
        RU = "ru"
        SV = "sv"
        TR = "tr"


    class azure.search.documents.indexes.models.SentimentSkillV3(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.V3.SentimentSkill'):
        context: str
        default_language_code: Optional[Union[str, SentimentSkillLanguage]]
        description: str
        include_opinion_mining: Optional[bool]
        inputs: list[InputFieldMappingEntry]
        model_version: Optional[str]
        name: str
        odata_type: Literal["#SentimentSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_language_code: Optional[Union[str, SentimentSkillLanguage]] = ..., 
                description: Optional[str] = ..., 
                include_opinion_mining: Optional[bool] = ..., 
                inputs: list[InputFieldMappingEntry], 
                model_version: Optional[str] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ServiceIndexersRuntime(_Model):
        beginning_time: datetime
        ending_time: datetime
        remaining_seconds: Optional[int]
        used_seconds: int

        @overload
        def __init__(
                self, 
                *, 
                beginning_time: datetime, 
                ending_time: datetime, 
                remaining_seconds: Optional[int] = ..., 
                used_seconds: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ShaperSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Util.ShaperSkill'):
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#ShaperSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SharePointConnectorAppRegistration(_Model):
        application_id: str
        federated_credential_id: str
        tenant_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                application_id: str, 
                federated_credential_id: str, 
                tenant_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.ShingleTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.ShingleTokenFilter'):
        filter_token: Optional[str]
        max_shingle_size: Optional[int]
        min_shingle_size: Optional[int]
        name: str
        odata_type: Literal["#ShingleTokenFilter"]
        output_unigrams: Optional[bool]
        output_unigrams_if_no_shingles: Optional[bool]
        token_separator: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                filter_token: Optional[str] = ..., 
                max_shingle_size: Optional[int] = ..., 
                min_shingle_size: Optional[int] = ..., 
                name: str, 
                output_unigrams: Optional[bool] = ..., 
                output_unigrams_if_no_shingles: Optional[bool] = ..., 
                token_separator: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SimilarityAlgorithm(_Model):
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SkillNames(_Model):
        skill_names: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                skill_names: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SnowballTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.SnowballTokenFilter'):
        language: Union[str, SnowballTokenFilterLanguage]
        name: str
        odata_type: Literal["#SnowballTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                language: Union[str, SnowballTokenFilterLanguage], 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SnowballTokenFilterLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ARMENIAN = "armenian"
        BASQUE = "basque"
        CATALAN = "catalan"
        DANISH = "danish"
        DUTCH = "dutch"
        ENGLISH = "english"
        FINNISH = "finnish"
        FRENCH = "french"
        GERMAN = "german"
        GERMAN2 = "german2"
        HUNGARIAN = "hungarian"
        ITALIAN = "italian"
        KP = "kp"
        LOVINS = "lovins"
        NORWEGIAN = "norwegian"
        PORTER = "porter"
        PORTUGUESE = "portuguese"
        ROMANIAN = "romanian"
        RUSSIAN = "russian"
        SPANISH = "spanish"
        SWEDISH = "swedish"
        TURKISH = "turkish"


    class azure.search.documents.indexes.models.SoftDeleteColumnDeletionDetectionPolicy(DataDeletionDetectionPolicy, discriminator='#Microsoft.Azure.Search.SoftDeleteColumnDeletionDetectionPolicy'):
        odata_type: Literal["#SoftDeleteColumnDeletionDetectionPolicy"]
        soft_delete_column_name: Optional[str]
        soft_delete_marker_value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                soft_delete_column_name: Optional[str] = ..., 
                soft_delete_marker_value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SplitSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.SplitSkill'):
        azure_open_ai_tokenizer_parameters: Optional[AzureOpenAITokenizerParameters]
        context: str
        default_language_code: Optional[Union[str, SplitSkillLanguage]]
        description: str
        inputs: list[InputFieldMappingEntry]
        maximum_page_length: Optional[int]
        maximum_pages_to_take: Optional[int]
        name: str
        odata_type: Literal["#SplitSkill"]
        outputs: list[OutputFieldMappingEntry]
        page_overlap_length: Optional[int]
        text_split_mode: Optional[Union[str, TextSplitMode]]
        unit: Optional[Union[str, SplitSkillUnit]]

        @overload
        def __init__(
                self, 
                *, 
                azure_open_ai_tokenizer_parameters: Optional[AzureOpenAITokenizerParameters] = ..., 
                context: Optional[str] = ..., 
                default_language_code: Optional[Union[str, SplitSkillLanguage]] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                maximum_page_length: Optional[int] = ..., 
                maximum_pages_to_take: Optional[int] = ..., 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                page_overlap_length: Optional[int] = ..., 
                text_split_mode: Optional[Union[str, TextSplitMode]] = ..., 
                unit: Optional[Union[str, SplitSkillUnit]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SplitSkillEncoderModelName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CL100_K_BASE = "cl100k_base"
        P50_K_BASE = "p50k_base"
        P50_K_EDIT = "p50k_edit"
        R50_K_BASE = "r50k_base"


    class azure.search.documents.indexes.models.SplitSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AM = "am"
        BS = "bs"
        CS = "cs"
        DA = "da"
        DE = "de"
        EN = "en"
        ES = "es"
        ET = "et"
        FI = "fi"
        FR = "fr"
        HE = "he"
        HI = "hi"
        HR = "hr"
        HU = "hu"
        ID = "id"
        IS = "is"
        IT = "it"
        JA = "ja"
        KO = "ko"
        LV = "lv"
        NB = "nb"
        NL = "nl"
        PL = "pl"
        PT = "pt"
        PT_BR = "pt-br"
        RU = "ru"
        SK = "sk"
        SL = "sl"
        SR = "sr"
        SV = "sv"
        TR = "tr"
        UR = "ur"
        ZH = "zh"


    class azure.search.documents.indexes.models.SplitSkillUnit(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_OPEN_AI_TOKENS = "azureOpenAITokens"
        CHARACTERS = "characters"


    class azure.search.documents.indexes.models.SqlIntegratedChangeTrackingPolicy(DataChangeDetectionPolicy, discriminator='#Microsoft.Azure.Search.SqlIntegratedChangeTrackingPolicy'):
        odata_type: Literal["#SqlIntegratedChangeTrackingPolicy"]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.StemmerOverrideTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.StemmerOverrideTokenFilter'):
        name: str
        odata_type: Literal["#StemmerOverrideTokenFilter"]
        rules: list[str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                rules: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.StemmerTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.StemmerTokenFilter'):
        language: Union[str, StemmerTokenFilterLanguage]
        name: str
        odata_type: Literal["#StemmerTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                language: Union[str, StemmerTokenFilterLanguage], 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.StemmerTokenFilterLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ARABIC = "arabic"
        ARMENIAN = "armenian"
        BASQUE = "basque"
        BRAZILIAN = "brazilian"
        BULGARIAN = "bulgarian"
        CATALAN = "catalan"
        CZECH = "czech"
        DANISH = "danish"
        DUTCH = "dutch"
        DUTCH_KP = "dutchKp"
        ENGLISH = "english"
        FINNISH = "finnish"
        FRENCH = "french"
        GALICIAN = "galician"
        GERMAN = "german"
        GERMAN2 = "german2"
        GREEK = "greek"
        HINDI = "hindi"
        HUNGARIAN = "hungarian"
        INDONESIAN = "indonesian"
        IRISH = "irish"
        ITALIAN = "italian"
        LATVIAN = "latvian"
        LIGHT_ENGLISH = "lightEnglish"
        LIGHT_FINNISH = "lightFinnish"
        LIGHT_FRENCH = "lightFrench"
        LIGHT_GERMAN = "lightGerman"
        LIGHT_HUNGARIAN = "lightHungarian"
        LIGHT_ITALIAN = "lightItalian"
        LIGHT_NORWEGIAN = "lightNorwegian"
        LIGHT_NYNORSK = "lightNynorsk"
        LIGHT_PORTUGUESE = "lightPortuguese"
        LIGHT_RUSSIAN = "lightRussian"
        LIGHT_SPANISH = "lightSpanish"
        LIGHT_SWEDISH = "lightSwedish"
        LOVINS = "lovins"
        MINIMAL_ENGLISH = "minimalEnglish"
        MINIMAL_FRENCH = "minimalFrench"
        MINIMAL_GALICIAN = "minimalGalician"
        MINIMAL_GERMAN = "minimalGerman"
        MINIMAL_NORWEGIAN = "minimalNorwegian"
        MINIMAL_NYNORSK = "minimalNynorsk"
        MINIMAL_PORTUGUESE = "minimalPortuguese"
        NORWEGIAN = "norwegian"
        PORTER2 = "porter2"
        PORTUGUESE = "portuguese"
        PORTUGUESE_RSLP = "portugueseRslp"
        POSSESSIVE_ENGLISH = "possessiveEnglish"
        ROMANIAN = "romanian"
        RUSSIAN = "russian"
        SORANI = "sorani"
        SPANISH = "spanish"
        SWEDISH = "swedish"
        TURKISH = "turkish"


    class azure.search.documents.indexes.models.StopAnalyzer(LexicalAnalyzer, discriminator='#Microsoft.Azure.Search.StopAnalyzer'):
        name: str
        odata_type: Literal["#StopAnalyzer"]
        stopwords: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                stopwords: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.StopwordsList(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ARABIC = "arabic"
        ARMENIAN = "armenian"
        BASQUE = "basque"
        BRAZILIAN = "brazilian"
        BULGARIAN = "bulgarian"
        CATALAN = "catalan"
        CZECH = "czech"
        DANISH = "danish"
        DUTCH = "dutch"
        ENGLISH = "english"
        FINNISH = "finnish"
        FRENCH = "french"
        GALICIAN = "galician"
        GERMAN = "german"
        GREEK = "greek"
        HINDI = "hindi"
        HUNGARIAN = "hungarian"
        INDONESIAN = "indonesian"
        IRISH = "irish"
        ITALIAN = "italian"
        LATVIAN = "latvian"
        NORWEGIAN = "norwegian"
        PERSIAN = "persian"
        PORTUGUESE = "portuguese"
        ROMANIAN = "romanian"
        RUSSIAN = "russian"
        SORANI = "sorani"
        SPANISH = "spanish"
        SWEDISH = "swedish"
        THAI = "thai"
        TURKISH = "turkish"


    class azure.search.documents.indexes.models.StopwordsTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.StopwordsTokenFilter'):
        ignore_case: Optional[bool]
        name: str
        odata_type: Literal["#StopwordsTokenFilter"]
        remove_trailing_stop_words: Optional[bool]
        stopwords: Optional[list[str]]
        stopwords_list: Optional[Union[str, StopwordsList]]

        @overload
        def __init__(
                self, 
                *, 
                ignore_case: Optional[bool] = ..., 
                name: str, 
                remove_trailing_stop_words: Optional[bool] = ..., 
                stopwords: Optional[list[str]] = ..., 
                stopwords_list: Optional[Union[str, StopwordsList]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SynonymMap(_Model):
        e_tag: Optional[str]
        encryption_key: Optional[SearchResourceEncryptionKey]
        format: Literal["solr"]
        name: str
        synonyms: list[str]

        @overload
        def __init__(
                self, 
                *, 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                name: str, 
                synonyms: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.SynonymTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.SynonymTokenFilter'):
        expand: Optional[bool]
        ignore_case: Optional[bool]
        name: str
        odata_type: Literal["#SynonymTokenFilter"]
        synonyms: list[str]

        @overload
        def __init__(
                self, 
                *, 
                expand: Optional[bool] = ..., 
                ignore_case: Optional[bool] = ..., 
                name: str, 
                synonyms: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.TagScoringFunction(_TagScoringFunction, ScoringFunction, discriminator='tag'):
        type: Literal["tag"]

        @overload
        def __init__(
                self, 
                *, 
                boost: float, 
                field_name: str, 
                interpolation: Optional[Union[str, ScoringFunctionInterpolation]] = ..., 
                parameters: TagScoringParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.TagScoringParameters(_Model):
        tags_parameter: str

        @overload
        def __init__(
                self, 
                *, 
                tags_parameter: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.TextSplitMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PAGES = "pages"
        SENTENCES = "sentences"


    class azure.search.documents.indexes.models.TextTranslationSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Text.TranslationSkill'):
        context: str
        default_from_language_code: Optional[Union[str, TextTranslationSkillLanguage]]
        default_to_language_code: Union[str, TextTranslationSkillLanguage]
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#TranslationSkill"]
        outputs: list[OutputFieldMappingEntry]
        suggested_from: Optional[Union[str, TextTranslationSkillLanguage]]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                default_from_language_code: Optional[Union[str, TextTranslationSkillLanguage]] = ..., 
                default_to_language_code: Union[str, TextTranslationSkillLanguage], 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                suggested_from: Optional[Union[str, TextTranslationSkillLanguage]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.TextTranslationSkillLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AF = "af"
        AR = "ar"
        BG = "bg"
        BN = "bn"
        BS = "bs"
        CA = "ca"
        CS = "cs"
        CY = "cy"
        DA = "da"
        DE = "de"
        EL = "el"
        EN = "en"
        ES = "es"
        ET = "et"
        FA = "fa"
        FI = "fi"
        FIL = "fil"
        FJ = "fj"
        FR = "fr"
        GA = "ga"
        HE = "he"
        HI = "hi"
        HR = "hr"
        HT = "ht"
        HU = "hu"
        ID = "id"
        IS = "is"
        IT = "it"
        JA = "ja"
        KN = "kn"
        KO = "ko"
        LT = "lt"
        LV = "lv"
        MG = "mg"
        MI = "mi"
        ML = "ml"
        MS = "ms"
        MT = "mt"
        MWW = "mww"
        NB = "nb"
        NL = "nl"
        OTQ = "otq"
        PA = "pa"
        PL = "pl"
        PT = "pt"
        PT_BR = "pt-br"
        PT_PT = "pt-PT"
        RO = "ro"
        RU = "ru"
        SK = "sk"
        SL = "sl"
        SM = "sm"
        SR_CYRL = "sr-Cyrl"
        SR_LATN = "sr-Latn"
        SV = "sv"
        SW = "sw"
        TA = "ta"
        TE = "te"
        TH = "th"
        TLH = "tlh"
        TLH_LATN = "tlh-Latn"
        TLH_PIQD = "tlh-Piqd"
        TO = "to"
        TR = "tr"
        TY = "ty"
        UK = "uk"
        UR = "ur"
        VI = "vi"
        YUA = "yua"
        YUE = "yue"
        ZH_HANS = "zh-Hans"
        ZH_HANT = "zh-Hant"


    class azure.search.documents.indexes.models.TextWeights(_Model):
        weights: dict[str, float]

        @overload
        def __init__(
                self, 
                *, 
                weights: dict[str, float]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.TokenCharacterKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DIGIT = "digit"
        LETTER = "letter"
        PUNCTUATION = "punctuation"
        SYMBOL = "symbol"
        WHITESPACE = "whitespace"


    class azure.search.documents.indexes.models.TokenFilter(_Model):
        name: str
        odata_type: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                odata_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.TokenFilterName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APOSTROPHE = "apostrophe"
        ARABIC_NORMALIZATION = "arabic_normalization"
        ASCII_FOLDING = "asciifolding"
        CJK_BIGRAM = "cjk_bigram"
        CJK_WIDTH = "cjk_width"
        CLASSIC = "classic"
        COMMON_GRAM = "common_grams"
        EDGE_N_GRAM = "edgeNGram_v2"
        ELISION = "elision"
        GERMAN_NORMALIZATION = "german_normalization"
        HINDI_NORMALIZATION = "hindi_normalization"
        INDIC_NORMALIZATION = "indic_normalization"
        KEYWORD_REPEAT = "keyword_repeat"
        K_STEM = "kstem"
        LENGTH = "length"
        LIMIT = "limit"
        LOWERCASE = "lowercase"
        N_GRAM = "nGram_v2"
        PERSIAN_NORMALIZATION = "persian_normalization"
        PHONETIC = "phonetic"
        PORTER_STEM = "porter_stem"
        REVERSE = "reverse"
        SCANDINAVIAN_FOLDING_NORMALIZATION = "scandinavian_folding"
        SCANDINAVIAN_NORMALIZATION = "scandinavian_normalization"
        SHINGLE = "shingle"
        SNOWBALL = "snowball"
        SORANI_NORMALIZATION = "sorani_normalization"
        STEMMER = "stemmer"
        STOPWORDS = "stopwords"
        TRIM = "trim"
        TRUNCATE = "truncate"
        UNIQUE = "unique"
        UPPERCASE = "uppercase"
        WORD_DELIMITER = "word_delimiter"


    class azure.search.documents.indexes.models.TruncateTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.TruncateTokenFilter'):
        length: Optional[int]
        name: str
        odata_type: Literal["#TruncateTokenFilter"]

        @overload
        def __init__(
                self, 
                *, 
                length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.UaxUrlEmailTokenizer(LexicalTokenizer, discriminator='#Microsoft.Azure.Search.UaxUrlEmailTokenizer'):
        max_token_length: Optional[int]
        name: str
        odata_type: Literal["#UaxUrlEmailTokenizer"]

        @overload
        def __init__(
                self, 
                *, 
                max_token_length: Optional[int] = ..., 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.UniqueTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.UniqueTokenFilter'):
        name: str
        odata_type: Literal["#UniqueTokenFilter"]
        only_on_same_position: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                only_on_same_position: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.UpdateKnowledgeSourceFileRequest(_Model):
        content: Union[str, bytes, IO[str], IO[bytes], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]]], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]], Optional[str]]]
        metadata: FileUploadMetadata

        @overload
        def __init__(
                self, 
                *, 
                content: FileType, 
                metadata: FileUploadMetadata
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.UploadKnowledgeSourceFileMultipartRequest(_Model):
        content: Union[str, bytes, IO[str], IO[bytes], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]]], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]], Optional[str]]]
        metadata: FileUploadMetadata

        @overload
        def __init__(
                self, 
                *, 
                content: FileType, 
                metadata: FileUploadMetadata
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VectorEncodingFormat(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PACKED_BIT = "packedBit"


    class azure.search.documents.indexes.models.VectorSearch(_Model):
        algorithms: Optional[list[VectorSearchAlgorithmConfiguration]]
        compressions: Optional[list[VectorSearchCompression]]
        profiles: Optional[list[VectorSearchProfile]]
        topic_graph_profiles: Optional[list[VectorSearchTopicGraphProfile]]
        vectorizers: Optional[list[VectorSearchVectorizer]]

        @overload
        def __init__(
                self, 
                *, 
                algorithms: Optional[list[VectorSearchAlgorithmConfiguration]] = ..., 
                compressions: Optional[list[VectorSearchCompression]] = ..., 
                profiles: Optional[list[VectorSearchProfile]] = ..., 
                topic_graph_profiles: Optional[list[VectorSearchTopicGraphProfile]] = ..., 
                vectorizers: Optional[list[VectorSearchVectorizer]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VectorSearchAlgorithmConfiguration(_Model):
        kind: str
        name: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VectorSearchAlgorithmKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXHAUSTIVE_KNN = "exhaustiveKnn"
        HNSW = "hnsw"


    class azure.search.documents.indexes.models.VectorSearchAlgorithmMetric(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COSINE = "cosine"
        DOT_PRODUCT = "dotProduct"
        EUCLIDEAN = "euclidean"
        HAMMING = "hamming"


    class azure.search.documents.indexes.models.VectorSearchCompression(_Model):
        compression_name: str
        kind: str
        rescoring_options: Optional[RescoringOptions]
        truncation_dimension: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                compression_name: str, 
                kind: str, 
                rescoring_options: Optional[RescoringOptions] = ..., 
                truncation_dimension: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VectorSearchCompressionKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BINARY_QUANTIZATION = "binaryQuantization"
        SCALAR_QUANTIZATION = "scalarQuantization"


    class azure.search.documents.indexes.models.VectorSearchCompressionRescoreStorageMethod(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISCARD_ORIGINALS = "discardOriginals"
        PRESERVE_ORIGINALS = "preserveOriginals"


    class azure.search.documents.indexes.models.VectorSearchCompressionTarget(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INT8 = "int8"


    class azure.search.documents.indexes.models.VectorSearchProfile(_Model):
        algorithm_configuration_name: str
        compression_name: Optional[str]
        name: str
        vectorizer_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                algorithm_configuration_name: str, 
                compression_name: Optional[str] = ..., 
                name: str, 
                vectorizer_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VectorSearchTopicGraphProfile(_Model):
        default_diversity_factor: Optional[float]
        default_kind: Union[str, VectorSearchTopicGraphKind]
        default_min_diversity_pool_size: Optional[int]
        index_name: str
        name: str

        @overload
        def __init__(
                self, 
                *, 
                default_diversity_factor: Optional[float] = ..., 
                default_kind: Union[str, VectorSearchTopicGraphKind], 
                default_min_diversity_pool_size: Optional[int] = ..., 
                index_name: str, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VectorSearchVectorizer(_Model):
        kind: str
        vectorizer_name: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str, 
                vectorizer_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VectorSearchVectorizerKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AI_SERVICES_VISION = "aiServicesVision"
        AML = "aml"
        AZURE_OPEN_AI = "azureOpenAI"
        CUSTOM_WEB_API = "customWebApi"
        OPEN_AI_COMPATIBLE = "openAICompatible"


    class azure.search.documents.indexes.models.VisionVectorizeSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Vision.VectorizeSkill'):
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        model_version: str
        name: str
        odata_type: Literal["#VectorizeSkill"]
        outputs: list[OutputFieldMappingEntry]

        @overload
        def __init__(
                self, 
                *, 
                context: Optional[str] = ..., 
                description: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                model_version: str, 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.VisualFeature(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADULT = "adult"
        BRANDS = "brands"
        CATEGORIES = "categories"
        DESCRIPTION = "description"
        FACES = "faces"
        OBJECTS = "objects"
        TAGS = "tags"


    class azure.search.documents.indexes.models.WebApiHttpHeaders(_Model):


    class azure.search.documents.indexes.models.WebApiSkill(SearchIndexerSkill, discriminator='#Microsoft.Skills.Custom.WebApiSkill'):
        auth_identity: Optional[SearchIndexerDataIdentity]
        auth_resource_id: Optional[str]
        batch_size: Optional[int]
        context: str
        degree_of_parallelism: Optional[int]
        description: str
        http_headers: Optional[WebApiHttpHeaders]
        http_method: Optional[str]
        inputs: list[InputFieldMappingEntry]
        name: str
        odata_type: Literal["#WebApiSkill"]
        outputs: list[OutputFieldMappingEntry]
        timeout: Optional[timedelta]
        uri: str

        @overload
        def __init__(
                self, 
                *, 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                auth_resource_id: Optional[str] = ..., 
                batch_size: Optional[int] = ..., 
                context: Optional[str] = ..., 
                degree_of_parallelism: Optional[int] = ..., 
                description: Optional[str] = ..., 
                http_headers: Optional[WebApiHttpHeaders] = ..., 
                http_method: Optional[str] = ..., 
                inputs: list[InputFieldMappingEntry], 
                name: Optional[str] = ..., 
                outputs: list[OutputFieldMappingEntry], 
                timeout: Optional[timedelta] = ..., 
                uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WebApiVectorizer(VectorSearchVectorizer, discriminator='customWebApi'):
        kind: Literal[VectorSearchVectorizerKind.CUSTOM_WEB_API]
        vectorizer_name: str
        web_api_parameters: Optional[WebApiVectorizerParameters]

        @overload
        def __init__(
                self, 
                *, 
                vectorizer_name: str, 
                web_api_parameters: Optional[WebApiVectorizerParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WebApiVectorizerParameters(_Model):
        auth_identity: Optional[SearchIndexerDataIdentity]
        auth_resource_id: Optional[str]
        http_headers: Optional[dict[str, str]]
        http_method: Optional[str]
        timeout: Optional[timedelta]
        url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                auth_identity: Optional[SearchIndexerDataIdentity] = ..., 
                auth_resource_id: Optional[str] = ..., 
                http_headers: Optional[dict[str, str]] = ..., 
                http_method: Optional[str] = ..., 
                timeout: Optional[timedelta] = ..., 
                url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WebKnowledgeSource(KnowledgeSource, discriminator='web'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.WEB]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]
        web_parameters: Optional[WebKnowledgeSourceParameters]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ..., 
                web_parameters: Optional[WebKnowledgeSourceParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WebKnowledgeSourceDomain(_Model):
        address: str
        include_subpages: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                address: str, 
                include_subpages: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WebKnowledgeSourceDomains(_Model):
        allowed_domains: Optional[list[WebKnowledgeSourceDomain]]
        blocked_domains: Optional[list[WebKnowledgeSourceDomain]]

        @overload
        def __init__(
                self, 
                *, 
                allowed_domains: Optional[list[WebKnowledgeSourceDomain]] = ..., 
                blocked_domains: Optional[list[WebKnowledgeSourceDomain]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WebKnowledgeSourceParameters(_Model):
        count: Optional[int]
        domains: Optional[WebKnowledgeSourceDomains]
        freshness: Optional[str]
        language: Optional[str]
        market: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                domains: Optional[WebKnowledgeSourceDomains] = ..., 
                freshness: Optional[str] = ..., 
                language: Optional[str] = ..., 
                market: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WordDelimiterTokenFilter(TokenFilter, discriminator='#Microsoft.Azure.Search.WordDelimiterTokenFilter'):
        catenate_all: Optional[bool]
        catenate_numbers: Optional[bool]
        catenate_words: Optional[bool]
        generate_number_parts: Optional[bool]
        generate_word_parts: Optional[bool]
        name: str
        odata_type: Literal["#WordDelimiterTokenFilter"]
        preserve_original: Optional[bool]
        protected_words: Optional[list[str]]
        split_on_case_change: Optional[bool]
        split_on_numerics: Optional[bool]
        stem_english_possessive: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                catenate_all: Optional[bool] = ..., 
                catenate_numbers: Optional[bool] = ..., 
                catenate_words: Optional[bool] = ..., 
                generate_number_parts: Optional[bool] = ..., 
                generate_word_parts: Optional[bool] = ..., 
                name: str, 
                preserve_original: Optional[bool] = ..., 
                protected_words: Optional[list[str]] = ..., 
                split_on_case_change: Optional[bool] = ..., 
                split_on_numerics: Optional[bool] = ..., 
                stem_english_possessive: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WorkIQKnowledgeSource(KnowledgeSource, discriminator='workIQ'):
        description: str
        e_tag: str
        encryption_key: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.WORK_IQ]
        name: str
        results_processing: Union[str, KnowledgeSourceResultsProcessing]
        work_iq_parameters: WorkIQKnowledgeSourceParameters

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                e_tag: Optional[str] = ..., 
                encryption_key: Optional[SearchResourceEncryptionKey] = ..., 
                name: str, 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ..., 
                work_iq_parameters: WorkIQKnowledgeSourceParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.indexes.models.WorkIQKnowledgeSourceParameters(_Model):
        entra_app_authentication: EntraAppAuthentication

        @overload
        def __init__(
                self, 
                *, 
                entra_app_authentication: EntraAppAuthentication
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.search.documents.indexes.types

    class azure.search.documents.indexes.types.AIServicesAccountIdentity(TypedDict):
        key "@odata.type": Required[Literal["#AIServicesByIdentity"]]
        key "description": str
        key "identity": Optional[SearchIndexerDataIdentity]
        key "subdomainUrl": Required[str]
        ``@odata.type``: Literal[#AIServicesByIdentity]
        description: str
        identity: SearchIndexerDataIdentity
        subdomainUrl: str


    class azure.search.documents.indexes.types.AIServicesAccountKey(TypedDict):
        key "@odata.type": Required[Literal["#AIServicesByKey"]]
        key "description": str
        key "key": Required[str]
        key "subdomainUrl": Required[str]
        ``@odata.type``: Literal[#AIServicesByKey]
        description: str
        key: str
        subdomainUrl: str


    class azure.search.documents.indexes.types.AIServicesVisionParameters(TypedDict, total=False):
        key "apiKey": str
        key "authIdentity": Optional[SearchIndexerDataIdentity]
        key "modelVersion": Required[Optional[str]]
        key "resourceUri": Required[str]
        apiKey: str
        authIdentity: SearchIndexerDataIdentity
        modelVersion: str
        resourceUri: str


    class azure.search.documents.indexes.types.AIServicesVisionVectorizer(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchVectorizerKind.AI_SERVICES_VISION]]
        key "name": Required[str]
        aiServicesVisionParameters: ForwardRef('AIServicesVisionParameters', module='types')
        kind: Literal[VectorSearchVectorizerKind.AI_SERVICES_VISION]
        name: str


    class azure.search.documents.indexes.types.AnalyzeTextOptions(TypedDict, total=False):
        key "analyzer": Union[str, LexicalAnalyzerName]
        key "normalizer": Union[str, LexicalNormalizerName]
        key "text": Required[str]
        key "tokenizer": Union[str, LexicalTokenizerName]
        analyzer: Union[str, LexicalAnalyzerName]
        charFilters: list[Union[str, CharFilterName]]
        normalizer: Union[str, LexicalNormalizerName]
        text: str
        tokenFilters: list[Union[str, TokenFilterName]]
        tokenizer: Union[str, LexicalTokenizerName]


    class azure.search.documents.indexes.types.AsciiFoldingTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#AsciiFoldingTokenFilter"]]
        key "name": Required[str]
        key "preserveOriginal": bool
        ``@odata.type``: Literal[#AsciiFoldingTokenFilter]
        name: str
        preserveOriginal: bool


    class azure.search.documents.indexes.types.AzureActiveDirectoryApplicationCredentials(TypedDict, total=False):
        key "applicationId": Required[str]
        key "applicationSecret": str
        applicationId: str
        applicationSecret: str


    class azure.search.documents.indexes.types.AzureBlobKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "azureBlobParameters": Required[AzureBlobKnowledgeSourceParameters]
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "kind": Required[Literal[KnowledgeSourceKind.AZURE_BLOB]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        azureBlobParameters: AzureBlobKnowledgeSourceParameters
        description: str
        encryptionKey: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.AZURE_BLOB]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.AzureBlobKnowledgeSourceParameters(TypedDict, total=False):
        key "connectionString": Required[str]
        key "containerName": Required[str]
        key "folderPath": Optional[str]
        key "ingestionParameters": Optional[KnowledgeSourceIngestionParameters]
        key "isADLSGen2": bool
        connectionString: str
        containerName: str
        createdResources: ForwardRef('CreatedResources', module='types')
        folderPath: str
        graphExtraction: ForwardRef('KnowledgeSourceGraphExtractionParameters', module='types')
        ingestionParameters: KnowledgeSourceIngestionParameters
        isADLSGen2: bool
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')


    class azure.search.documents.indexes.types.AzureMachineLearningParameters(TypedDict, total=False):
        key "key": Optional[str]
        key "modelName": Union[str, AIFoundryModelCatalogName]
        key "region": Optional[str]
        key "resourceId": Optional[str]
        key "timeout": Optional[str]
        key "uri": Required[Optional[str]]
        key: str
        modelName: Union[str, AIFoundryModelCatalogName]
        region: str
        resourceId: str
        timeout: str
        uri: str


    class azure.search.documents.indexes.types.AzureMachineLearningSkill(TypedDict):
        key "@odata.type": Required[Literal["#AmlSkill"]]
        key "context": str
        key "degreeOfParallelism": Optional[int]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "key": Optional[str]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        key "region": Optional[str]
        key "resourceId": Optional[str]
        key "timeout": Optional[str]
        key "uri": Optional[str]
        ``@odata.type``: Literal[#AmlSkill]
        context: str
        degreeOfParallelism: int
        description: str
        inputs: list[InputFieldMappingEntry]
        key: str
        name: str
        outputs: list[OutputFieldMappingEntry]
        region: str
        resourceId: str
        timeout: str
        uri: str


    class azure.search.documents.indexes.types.AzureMachineLearningVectorizer(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchVectorizerKind.AML]]
        key "name": Required[str]
        amlParameters: ForwardRef('AzureMachineLearningParameters', module='types')
        kind: Literal[VectorSearchVectorizerKind.AML]
        name: str


    class azure.search.documents.indexes.types.AzureOpenAIEmbeddingSkill(TypedDict):
        key "@odata.type": Required[Literal["#AzureOpenAIEmbeddingSkill"]]
        key "apiKey": str
        key "context": str
        key "deploymentId": str
        key "description": str
        key "dimensions": Optional[int]
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "modelName": Union[str, AzureOpenAIModelName]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        key "resourceUri": str
        ``@odata.type``: Literal[#AzureOpenAIEmbeddingSkill]
        apiKey: str
        authIdentity: ForwardRef('SearchIndexerDataIdentity', module='types')
        context: str
        deploymentId: str
        description: str
        dimensions: int
        inputs: list[InputFieldMappingEntry]
        modelName: Union[str, AzureOpenAIModelName]
        name: str
        outputs: list[OutputFieldMappingEntry]
        resourceUri: str


    class azure.search.documents.indexes.types.AzureOpenAITokenizerParameters(TypedDict, total=False):
        key "encoderModelName": Optional[Union[str, SplitSkillEncoderModelName]]
        allowedSpecialTokens: list[str]
        encoderModelName: Union[str, SplitSkillEncoderModelName]


    class azure.search.documents.indexes.types.AzureOpenAIVectorizer(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchVectorizerKind.AZURE_OPEN_AI]]
        key "name": Required[str]
        azureOpenAIParameters: ForwardRef('AzureOpenAIVectorizerParameters', module='types')
        kind: Literal[VectorSearchVectorizerKind.AZURE_OPEN_AI]
        name: str


    class azure.search.documents.indexes.types.AzureOpenAIVectorizerParameters(TypedDict, total=False):
        key "apiKey": str
        key "deploymentId": str
        key "modelName": Union[str, AzureOpenAIModelName]
        key "resourceUri": str
        apiKey: str
        authIdentity: ForwardRef('SearchIndexerDataIdentity', module='types')
        deploymentId: str
        modelName: Union[str, AzureOpenAIModelName]
        resourceUri: str


    class azure.search.documents.indexes.types.BM25SimilarityAlgorithm(TypedDict):
        key "@odata.type": Required[Literal["#BM25Similarity"]]
        key "b": Optional[float]
        key "k1": Optional[float]
        ``@odata.type``: Literal[#BM25Similarity]
        b: float
        k1: float


    class azure.search.documents.indexes.types.BinaryQuantizationCompression(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchCompressionKind.BINARY_QUANTIZATION]]
        key "name": Required[str]
        key "rescoringOptions": Optional[RescoringOptions]
        key "truncationDimension": Optional[int]
        kind: Literal[VectorSearchCompressionKind.BINARY_QUANTIZATION]
        name: str
        rescoringOptions: RescoringOptions
        truncationDimension: int


    class azure.search.documents.indexes.types.ChatCompletionCommonModelParameters(TypedDict, total=False):
        key "frequencyPenalty": Optional[float]
        key "maxTokens": Optional[int]
        key "model": Optional[str]
        key "presencePenalty": Optional[float]
        key "seed": Optional[int]
        key "stop": Optional[list[str]]
        key "temperature": Optional[float]
        frequencyPenalty: float
        maxTokens: int
        model: str
        presencePenalty: float
        seed: int
        stop: list[str]
        temperature: float


    class azure.search.documents.indexes.types.ChatCompletionResponseFormat(TypedDict, total=False):
        key "jsonSchemaProperties": Optional[ChatCompletionSchemaProperties]
        key "type": Union[str, ChatCompletionResponseFormatType]
        jsonSchemaProperties: ChatCompletionSchemaProperties
        type: Union[str, ChatCompletionResponseFormatType]


    class azure.search.documents.indexes.types.ChatCompletionSchema(TypedDict, total=False):
        key "additionalProperties": bool
        key "properties": str
        key "type": str
        additionalProperties: bool
        properties: str
        required: list[str]
        type: str


    class azure.search.documents.indexes.types.ChatCompletionSchemaProperties(TypedDict, total=False):
        key "description": Optional[str]
        key "name": Optional[str]
        key "strict": bool
        description: str
        name: str
        schema: ForwardRef('ChatCompletionSchema', module='types')
        strict: bool


    class azure.search.documents.indexes.types.ChatCompletionSkill(TypedDict):
        key "@odata.type": Required[Literal["#ChatCompletionSkill"]]
        key "apiKey": str
        key "authIdentity": Optional[SearchIndexerDataIdentity]
        key "context": str
        key "description": str
        key "extraParameters": Optional[dict[str, Any]]
        key "extraParametersBehavior": Union[str, ChatCompletionExtraParametersBehavior]
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        key "uri": Required[str]
        ``@odata.type``: Literal[#ChatCompletionSkill]
        apiKey: str
        authIdentity: SearchIndexerDataIdentity
        commonModelParameters: ForwardRef('ChatCompletionCommonModelParameters', module='types')
        context: str
        description: str
        extraParameters: dict[str, Any]
        extraParametersBehavior: Union[str, ChatCompletionExtraParametersBehavior]
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]
        responseFormat: ForwardRef('ChatCompletionResponseFormat', module='types')
        uri: str


    class azure.search.documents.indexes.types.CjkBigramTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#CjkBigramTokenFilter"]]
        key "name": Required[str]
        key "outputUnigrams": bool
        ``@odata.type``: Literal[#CjkBigramTokenFilter]
        ignoreScripts: list[Union[str, CjkBigramTokenFilterScripts]]
        name: str
        outputUnigrams: bool


    class azure.search.documents.indexes.types.ClassicSimilarityAlgorithm(TypedDict):
        key "@odata.type": Required[Literal["#ClassicSimilarity"]]
        ``@odata.type``: Literal[#ClassicSimilarity]


    class azure.search.documents.indexes.types.ClassicTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#ClassicTokenizer"]]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#ClassicTokenizer]
        maxTokenLength: int
        name: str


    class azure.search.documents.indexes.types.CognitiveServicesAccountKey(TypedDict):
        key "@odata.type": Required[Literal["#CognitiveServicesByKey"]]
        key "description": str
        key "key": Required[str]
        ``@odata.type``: Literal[#CognitiveServicesByKey]
        description: str
        key: str


    class azure.search.documents.indexes.types.CommonGramTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#CommonGramTokenFilter"]]
        key "commonWords": Required[list[str]]
        key "ignoreCase": bool
        key "name": Required[str]
        key "queryMode": bool
        ``@odata.type``: Literal[#CommonGramTokenFilter]
        commonWords: list[str]
        ignoreCase: bool
        name: str
        queryMode: bool


    class azure.search.documents.indexes.types.ConditionalSkill(TypedDict):
        key "@odata.type": Required[Literal["#ConditionalSkill"]]
        key "context": str
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#ConditionalSkill]
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.ContentColumnMapping(TypedDict, total=False):
        key "name": Required[str]
        key "searchFieldType": Required[str]
        key "sourceField": Required[str]
        name: str
        searchFieldType: str
        sourceField: str


    class azure.search.documents.indexes.types.ContentUnderstandingSkill(TypedDict):
        key "@odata.type": Required[Literal["#ContentUnderstandingSkill"]]
        key "chunkingProperties": Optional[ContentUnderstandingSkillChunkingProperties]
        key "context": str
        key "description": str
        key "extractionOptions": Optional[list[Union[str, ContentUnderstandingSkillExtractionOptions]]]
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "modelDeployment": str
        key "modelName": str
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#ContentUnderstandingSkill]
        chunkingProperties: ContentUnderstandingSkillChunkingProperties
        context: str
        description: str
        extractionOptions: list[Union[str, ContentUnderstandingSkillExtractionOptions]]
        inputs: list[InputFieldMappingEntry]
        modelDeployment: str
        modelName: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.ContentUnderstandingSkillChunkingProperties(TypedDict, total=False):
        key "maximumLength": Optional[int]
        key "method": Union[str, ContentUnderstandingSkillChunkingMethod]
        key "overlapLength": Optional[int]
        key "unit": Optional[Union[str, ContentUnderstandingSkillChunkingUnit]]
        maximumLength: int
        method: Union[str, ContentUnderstandingSkillChunkingMethod]
        overlapLength: int
        unit: Union[str, ContentUnderstandingSkillChunkingUnit]


    class azure.search.documents.indexes.types.CorsOptions(TypedDict, total=False):
        key "allowedOrigins": Required[list[str]]
        key "maxAgeInSeconds": Optional[int]
        allowedOrigins: list[str]
        maxAgeInSeconds: int


    class azure.search.documents.indexes.types.CreatedResources(TypedDict, total=False):


    class azure.search.documents.indexes.types.CustomAnalyzer(TypedDict):
        key "@odata.type": Required[Literal["#CustomAnalyzer"]]
        key "name": Required[str]
        key "tokenizer": Required[Union[str, LexicalTokenizerName]]
        ``@odata.type``: Literal[#CustomAnalyzer]
        charFilters: list[Union[str, CharFilterName]]
        name: str
        tokenFilters: list[Union[str, TokenFilterName]]
        tokenizer: Union[str, LexicalTokenizerName]


    class azure.search.documents.indexes.types.CustomEntity(TypedDict, total=False):
        key "accentSensitive": Optional[bool]
        key "aliases": Optional[list[CustomEntityAlias]]
        key "caseSensitive": Optional[bool]
        key "defaultAccentSensitive": Optional[bool]
        key "defaultCaseSensitive": Optional[bool]
        key "defaultFuzzyEditDistance": Optional[int]
        key "description": Optional[str]
        key "fuzzyEditDistance": Optional[int]
        key "id": Optional[str]
        key "name": Required[str]
        key "subtype": Optional[str]
        key "type": Optional[str]
        accentSensitive: bool
        aliases: list[CustomEntityAlias]
        caseSensitive: bool
        defaultAccentSensitive: bool
        defaultCaseSensitive: bool
        defaultFuzzyEditDistance: int
        description: str
        fuzzyEditDistance: int
        id: str
        name: str
        subtype: str
        type: str


    class azure.search.documents.indexes.types.CustomEntityAlias(TypedDict, total=False):
        key "accentSensitive": Optional[bool]
        key "caseSensitive": Optional[bool]
        key "fuzzyEditDistance": Optional[int]
        key "text": Required[str]
        accentSensitive: bool
        caseSensitive: bool
        fuzzyEditDistance: int
        text: str


    class azure.search.documents.indexes.types.CustomEntityLookupSkill(TypedDict):
        key "@odata.type": Required[Literal["#CustomEntityLookupSkill"]]
        key "context": str
        key "defaultLanguageCode": Optional[Union[str, CustomEntityLookupSkillLanguage]]
        key "description": str
        key "entitiesDefinitionUri": Optional[str]
        key "globalDefaultAccentSensitive": Optional[bool]
        key "globalDefaultCaseSensitive": Optional[bool]
        key "globalDefaultFuzzyEditDistance": Optional[int]
        key "inlineEntitiesDefinition": Optional[list[CustomEntity]]
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#CustomEntityLookupSkill]
        context: str
        defaultLanguageCode: Union[str, CustomEntityLookupSkillLanguage]
        description: str
        entitiesDefinitionUri: str
        globalDefaultAccentSensitive: bool
        globalDefaultCaseSensitive: bool
        globalDefaultFuzzyEditDistance: int
        inlineEntitiesDefinition: list[CustomEntity]
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.CustomNormalizer(TypedDict):
        key "@odata.type": Required[Literal["#CustomNormalizer"]]
        key "name": Required[str]
        ``@odata.type``: Literal[#CustomNormalizer]
        charFilters: list[Union[str, CharFilterName]]
        name: str
        tokenFilters: list[Union[str, TokenFilterName]]


    class azure.search.documents.indexes.types.DataSourceCredentials(TypedDict, total=False):
        key "connectionString": str
        connectionString: str


    class azure.search.documents.indexes.types.DefaultCognitiveServicesAccount(TypedDict):
        key "@odata.type": Required[Literal["#DefaultCognitiveServices"]]
        key "description": str
        ``@odata.type``: Literal[#DefaultCognitiveServices]
        description: str


    class azure.search.documents.indexes.types.DictionaryDecompounderTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#DictionaryDecompounderTokenFilter"]]
        key "maxSubwordSize": int
        key "minSubwordSize": int
        key "minWordSize": int
        key "name": Required[str]
        key "onlyLongestMatch": bool
        key "wordList": Required[list[str]]
        ``@odata.type``: Literal[#DictionaryDecompounderTokenFilter]
        maxSubwordSize: int
        minSubwordSize: int
        minWordSize: int
        name: str
        onlyLongestMatch: bool
        wordList: list[str]


    class azure.search.documents.indexes.types.DistanceScoringFunction(TypedDict, total=False):
        key "boost": Required[float]
        key "distance": Required[DistanceScoringParameters]
        key "fieldName": Required[str]
        key "interpolation": Union[str, ScoringFunctionInterpolation]
        key "type": Required[Literal["distance"]]
        boost: float
        distance: DistanceScoringParameters
        fieldName: str
        interpolation: Union[str, ScoringFunctionInterpolation]
        type: Literal[distance]


    class azure.search.documents.indexes.types.DistanceScoringParameters(TypedDict, total=False):
        key "boostingDistance": Required[float]
        key "referencePointParameter": Required[str]
        boostingDistance: float
        referencePointParameter: str


    class azure.search.documents.indexes.types.DocumentExtractionSkill(TypedDict):
        key "@odata.type": Required[Literal["#DocumentExtractionSkill"]]
        key "configuration": Optional[dict[str, Any]]
        key "context": str
        key "dataToExtract": Optional[str]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        key "parsingMode": Optional[str]
        ``@odata.type``: Literal[#DocumentExtractionSkill]
        configuration: dict[str, Any]
        context: str
        dataToExtract: str
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]
        parsingMode: str


    class azure.search.documents.indexes.types.DocumentIntelligenceLayoutSkill(TypedDict):
        key "@odata.type": Required[Literal["#DocumentIntelligenceLayoutSkill"]]
        key "chunkingProperties": Optional[DocumentIntelligenceLayoutSkillChunkingProperties]
        key "context": str
        key "description": str
        key "extractionOptions": Optional[list[Union[str, DocumentIntelligenceLayoutSkillExtractionOptions]]]
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "markdownHeaderDepth": Optional[Union[str, DocumentIntelligenceLayoutSkillMarkdownHeaderDepth]]
        key "name": str
        key "outputFormat": Optional[Union[str, DocumentIntelligenceLayoutSkillOutputFormat]]
        key "outputMode": Optional[Union[str, DocumentIntelligenceLayoutSkillOutputMode]]
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#DocumentIntelligenceLayoutSkill]
        chunkingProperties: DocumentIntelligenceLayoutSkillChunkingProperties
        context: str
        description: str
        extractionOptions: list[Union[str, DocumentIntelligenceLayoutSkillExtractionOptions]]
        inputs: list[InputFieldMappingEntry]
        markdownHeaderDepth: Union[str, DocumentIntelligenceLayoutSkillMarkdownHeaderDepth]
        name: str
        outputFormat: Union[str, DocumentIntelligenceLayoutSkillOutputFormat]
        outputMode: Union[str, DocumentIntelligenceLayoutSkillOutputMode]
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.DocumentIntelligenceLayoutSkillChunkingProperties(TypedDict, total=False):
        key "maximumLength": Optional[int]
        key "overlapLength": Optional[int]
        key "unit": Optional[Union[str, DocumentIntelligenceLayoutSkillChunkingUnit]]
        maximumLength: int
        overlapLength: int
        unit: Union[str, DocumentIntelligenceLayoutSkillChunkingUnit]


    class azure.search.documents.indexes.types.DocumentKeysOrIds(TypedDict, total=False):
        datasourceDocumentIds: list[str]
        documentKeys: list[str]


    class azure.search.documents.indexes.types.EdgeNGramTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#EdgeNGramTokenFilter"]]
        key "maxGram": int
        key "minGram": int
        key "name": Required[str]
        key "side": Union[str, EdgeNGramTokenFilterSide]
        ``@odata.type``: Literal[#EdgeNGramTokenFilter]
        maxGram: int
        minGram: int
        name: str
        side: Union[str, EdgeNGramTokenFilterSide]


    class azure.search.documents.indexes.types.EdgeNGramTokenFilterV2(TypedDict):
        key "@odata.type": Required[Literal["#EdgeNGramTokenFilterV2"]]
        key "maxGram": int
        key "minGram": int
        key "name": Required[str]
        key "side": Union[str, EdgeNGramTokenFilterSide]
        ``@odata.type``: Literal[#EdgeNGramTokenFilterV2]
        maxGram: int
        minGram: int
        name: str
        side: Union[str, EdgeNGramTokenFilterSide]


    class azure.search.documents.indexes.types.EdgeNGramTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#EdgeNGramTokenizer"]]
        key "maxGram": int
        key "minGram": int
        key "name": Required[str]
        ``@odata.type``: Literal[#EdgeNGramTokenizer]
        maxGram: int
        minGram: int
        name: str
        tokenChars: list[Union[str, TokenCharacterKind]]


    class azure.search.documents.indexes.types.ElisionTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#ElisionTokenFilter"]]
        key "name": Required[str]
        ``@odata.type``: Literal[#ElisionTokenFilter]
        articles: list[str]
        name: str


    class azure.search.documents.indexes.types.EmbeddingColumnMapping(TypedDict, total=False):
        key "name": Required[str]
        key "sourceField": Required[str]
        name: str
        sourceField: str


    class azure.search.documents.indexes.types.EntityLinkingSkill(TypedDict):
        key "@odata.type": Required[Literal["#EntityLinkingSkill"]]
        key "context": str
        key "defaultLanguageCode": Optional[str]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "minimumPrecision": float
        key "modelVersion": Optional[str]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#EntityLinkingSkill]
        context: str
        defaultLanguageCode: str
        description: str
        inputs: list[InputFieldMappingEntry]
        minimumPrecision: float
        modelVersion: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.EntityRecognitionSkillV3(TypedDict):
        key "@odata.type": Required[Literal["#EntityRecognitionSkill"]]
        key "context": str
        key "defaultLanguageCode": Optional[Union[str, EntityRecognitionSkillLanguage]]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "minimumPrecision": float
        key "modelVersion": Optional[str]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#EntityRecognitionSkill]
        categories: list[Union[str, EntityCategory]]
        context: str
        defaultLanguageCode: Union[str, EntityRecognitionSkillLanguage]
        description: str
        inputs: list[InputFieldMappingEntry]
        minimumPrecision: float
        modelVersion: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.EntraAppAuthentication(TypedDict, total=False):
        key "applicationId": Required[str]
        key "federatedCredentialId": Required[str]
        key "tenantId": str
        applicationId: str
        federatedCredentialId: str
        tenantId: str


    class azure.search.documents.indexes.types.ExhaustiveKnnAlgorithmConfiguration(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchAlgorithmKind.EXHAUSTIVE_KNN]]
        key "name": Required[str]
        exhaustiveKnnParameters: ForwardRef('ExhaustiveKnnParameters', module='types')
        kind: Literal[VectorSearchAlgorithmKind.EXHAUSTIVE_KNN]
        name: str


    class azure.search.documents.indexes.types.ExhaustiveKnnParameters(TypedDict, total=False):
        key "metric": Optional[Union[str, VectorSearchAlgorithmMetric]]
        metric: Union[str, VectorSearchAlgorithmMetric]


    class azure.search.documents.indexes.types.FabricDataAgentKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "fabricDataAgentParameters": Required[FabricDataAgentKnowledgeSourceParameters]
        key "kind": Required[Literal[KnowledgeSourceKind.FABRIC_DATA_AGENT]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        fabricDataAgentParameters: FabricDataAgentKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.FABRIC_DATA_AGENT]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.FabricDataAgentKnowledgeSourceParameters(TypedDict, total=False):
        key "dataAgentId": Required[str]
        key "workspaceId": Required[str]
        dataAgentId: str
        workspaceId: str


    class azure.search.documents.indexes.types.FabricOntologyKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "fabricOntologyParameters": Required[FabricOntologyKnowledgeSourceParameters]
        key "kind": Required[Literal[KnowledgeSourceKind.FABRIC_ONTOLOGY]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        fabricOntologyParameters: FabricOntologyKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.FABRIC_ONTOLOGY]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.FabricOntologyKnowledgeSourceParameters(TypedDict, total=False):
        key "ontologyId": Required[str]
        key "workspaceId": Required[str]
        ontologyId: str
        workspaceId: str


    class azure.search.documents.indexes.types.FieldMapping(TypedDict, total=False):
        key "mappingFunction": Optional[FieldMappingFunction]
        key "sourceFieldName": Required[str]
        key "targetFieldName": str
        mappingFunction: FieldMappingFunction
        sourceFieldName: str
        targetFieldName: str


    class azure.search.documents.indexes.types.FieldMappingFunction(TypedDict, total=False):
        key "name": Required[str]
        key "parameters": Optional[dict[str, Any]]
        name: str
        parameters: dict[str, Any]


    class azure.search.documents.indexes.types.FileKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "fileParameters": Required[FileKnowledgeSourceParameters]
        key "kind": Required[Literal[KnowledgeSourceKind.FILE]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        corsOptions: ForwardRef('CorsOptions', module='types')
        description: str
        encryptionKey: SearchResourceEncryptionKey
        fileParameters: FileKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.FILE]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.FileKnowledgeSourceParameters(TypedDict, total=False):
        key "ingestionParameters": Optional[KnowledgeSourceIngestionParameters]
        createdResources: ForwardRef('CreatedResources', module='types')
        ingestionParameters: KnowledgeSourceIngestionParameters


    class azure.search.documents.indexes.types.FileUploadMetadata(TypedDict, total=False):
        key "fileName": str
        fileName: str
        metadata: dict[str, str]


    class azure.search.documents.indexes.types.FreshnessScoringFunction(TypedDict, total=False):
        key "boost": Required[float]
        key "fieldName": Required[str]
        key "freshness": Required[FreshnessScoringParameters]
        key "interpolation": Union[str, ScoringFunctionInterpolation]
        key "type": Required[Literal["freshness"]]
        boost: float
        fieldName: str
        freshness: FreshnessScoringParameters
        interpolation: Union[str, ScoringFunctionInterpolation]
        type: Literal[freshness]


    class azure.search.documents.indexes.types.FreshnessScoringParameters(TypedDict, total=False):
        key "boostingDuration": Required[str]
        boostingDuration: str


    class azure.search.documents.indexes.types.GraphFieldMappings(TypedDict, total=False):
        key "assertionIdField": Required[str]
        key "confidenceField": Required[str]
        key "factIdField": Required[str]
        key "graphNameField": Required[str]
        key "objectBoolField": Required[str]
        key "objectConfidenceField": Required[str]
        key "objectDateTimeField": Required[str]
        key "objectDoubleField": Required[str]
        key "objectField": Required[str]
        key "objectIdDisplayNameField": Required[str]
        key "objectIdField": Required[str]
        key "objectStringField": Required[str]
        key "objectTypeField": Required[str]
        key "predicateConfidenceField": Required[str]
        key "predicateField": Required[str]
        key "sourceChunkIdField": Required[str]
        key "sourceParentIdField": Required[str]
        key "subjectConfidenceField": Required[str]
        key "subjectField": Required[str]
        key "subjectIdDisplayNameField": Required[str]
        key "subjectIdField": Required[str]
        key "subjectTypeField": Required[str]
        assertionIdField: str
        confidenceField: str
        factIdField: str
        graphNameField: str
        objectBoolField: str
        objectConfidenceField: str
        objectDateTimeField: str
        objectDoubleField: str
        objectField: str
        objectIdDisplayNameField: str
        objectIdField: str
        objectStringField: str
        objectTypeField: str
        predicateConfidenceField: str
        predicateField: str
        sourceChunkIdField: str
        sourceParentIdField: str
        subjectConfidenceField: str
        subjectField: str
        subjectIdDisplayNameField: str
        subjectIdField: str
        subjectTypeField: str


    class azure.search.documents.indexes.types.GraphProfile(TypedDict, total=False):
        key "fields": Required[GraphFieldMappings]
        key "kind": Required[Union[str, GraphProfileKind]]
        key "provenanceIndexName": str
        fields: GraphFieldMappings
        kind: Union[str, GraphProfileKind]
        provenanceIndexName: str


    class azure.search.documents.indexes.types.HighWaterMarkChangeDetectionPolicy(TypedDict):
        key "@odata.type": Required[Literal["#HighWaterMarkChangeDetectionPolicy"]]
        key "highWaterMarkColumnName": Required[str]
        ``@odata.type``: Literal[#HighWaterMarkChangeDetectionPolicy]
        highWaterMarkColumnName: str


    class azure.search.documents.indexes.types.HnswAlgorithmConfiguration(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchAlgorithmKind.HNSW]]
        key "name": Required[str]
        hnswParameters: ForwardRef('HnswParameters', module='types')
        kind: Literal[VectorSearchAlgorithmKind.HNSW]
        name: str


    class azure.search.documents.indexes.types.HnswParameters(TypedDict, total=False):
        key "efConstruction": int
        key "efSearch": int
        key "m": int
        key "metric": Optional[Union[str, VectorSearchAlgorithmMetric]]
        efConstruction: int
        efSearch: int
        m: int
        metric: Union[str, VectorSearchAlgorithmMetric]


    class azure.search.documents.indexes.types.ImageAnalysisSkill(TypedDict):
        key "@odata.type": Required[Literal["#ImageAnalysisSkill"]]
        key "context": str
        key "defaultLanguageCode": Union[str, ImageAnalysisSkillLanguage]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#ImageAnalysisSkill]
        context: str
        defaultLanguageCode: Union[str, ImageAnalysisSkillLanguage]
        description: str
        details: list[Union[str, ImageDetail]]
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]
        visualFeatures: list[Union[str, VisualFeature]]


    class azure.search.documents.indexes.types.IndexedOneLakeKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "indexedOneLakeParameters": Required[IndexedOneLakeKnowledgeSourceParameters]
        key "kind": Required[Literal[KnowledgeSourceKind.INDEXED_ONELAKE]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        indexedOneLakeParameters: IndexedOneLakeKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.INDEXED_ONELAKE]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.IndexedOneLakeKnowledgeSourceParameters(TypedDict, total=False):
        key "fabricWorkspaceId": Required[str]
        key "ingestionParameters": Optional[KnowledgeSourceIngestionParameters]
        key "lakehouseId": Required[str]
        key "targetPath": Optional[str]
        createdResources: ForwardRef('CreatedResources', module='types')
        fabricWorkspaceId: str
        ingestionParameters: KnowledgeSourceIngestionParameters
        lakehouseId: str
        targetPath: str


    class azure.search.documents.indexes.types.IndexedSharePointKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "indexedSharePointParameters": Required[IndexedSharePointKnowledgeSourceParameters]
        key "kind": Required[Literal[KnowledgeSourceKind.INDEXED_SHARE_POINT]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        indexedSharePointParameters: IndexedSharePointKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.INDEXED_SHARE_POINT]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.IndexedSharePointKnowledgeSourceParameters(TypedDict, total=False):
        key "connectionString": Required[str]
        key "containerName": Required[Union[str, IndexedSharePointContainerName]]
        key "ingestionParameters": Optional[KnowledgeSourceIngestionParameters]
        key "query": Optional[str]
        connectionString: str
        containerName: Union[str, IndexedSharePointContainerName]
        createdResources: ForwardRef('CreatedResources', module='types')
        ingestionParameters: KnowledgeSourceIngestionParameters
        query: str


    class azure.search.documents.indexes.types.IndexedSqlKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "indexedSqlParameters": Required[IndexedSqlKnowledgeSourceParameters]
        key "kind": Required[Literal[KnowledgeSourceKind.INDEXED_SQL]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        indexedSqlParameters: IndexedSqlKnowledgeSourceParameters
        kind: Literal[KnowledgeSourceKind.INDEXED_SQL]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.IndexedSqlKnowledgeSourceParameters(TypedDict, total=False):
        key "connectionString": Required[str]
        key "highWaterMarkColumnName": str
        key "ingestionParameters": Optional[KnowledgeSourceIngestionParameters]
        key "tableOrView": Required[str]
        connectionString: str
        contentColumns: list[ContentColumnMapping]
        createdResources: ForwardRef('CreatedResources', module='types')
        embeddingColumns: list[EmbeddingColumnMapping]
        highWaterMarkColumnName: str
        ingestionParameters: KnowledgeSourceIngestionParameters
        tableOrView: str


    class azure.search.documents.indexes.types.IndexerResyncBody(TypedDict, total=False):
        key "options": Optional[list[Union[str, IndexerResyncOption]]]
        options: list[Union[str, IndexerResyncOption]]


    class azure.search.documents.indexes.types.IndexingParameters(TypedDict, total=False):
        key "batchSize": Optional[int]
        key "maxFailedItems": Optional[int]
        key "maxFailedItemsPerBatch": Optional[int]
        batchSize: int
        configuration: ForwardRef('IndexingParametersConfiguration', module='types')
        maxFailedItems: int
        maxFailedItemsPerBatch: int


    class azure.search.documents.indexes.types.IndexingParametersConfiguration(TypedDict, total=False):
        key "allowSkillsetToReadFileData": bool
        key "dataToExtract": Union[str, BlobIndexerDataToExtract]
        key "delimitedTextDelimiter": str
        key "delimitedTextHeaders": str
        key "documentRoot": str
        key "excludedFileNameExtensions": str
        key "executionEnvironment": Union[str, IndexerExecutionEnvironment]
        key "failOnUnprocessableDocument": bool
        key "failOnUnsupportedContentType": bool
        key "firstLineContainsHeaders": bool
        key "imageAction": Union[str, BlobIndexerImageAction]
        key "indexStorageMetadataOnlyForOversizedDocuments": bool
        key "indexedFileNameExtensions": str
        key "markdownHeaderDepth": Optional[Union[str, MarkdownHeaderDepth]]
        key "markdownParsingSubmode": Optional[Union[str, MarkdownParsingSubmode]]
        key "parsingMode": Union[str, BlobIndexerParsingMode]
        key "pdfTextRotationAlgorithm": Union[str, BlobIndexerPDFTextRotationAlgorithm]
        key "queryTimeout": str
        key "refreshAllAcls": bool
        allowSkillsetToReadFileData: bool
        dataToExtract: Union[str, BlobIndexerDataToExtract]
        delimitedTextDelimiter: str
        delimitedTextHeaders: str
        documentRoot: str
        excludedFileNameExtensions: str
        executionEnvironment: Union[str, IndexerExecutionEnvironment]
        failOnUnprocessableDocument: bool
        failOnUnsupportedContentType: bool
        firstLineContainsHeaders: bool
        imageAction: Union[str, BlobIndexerImageAction]
        indexStorageMetadataOnlyForOversizedDocuments: bool
        indexedFileNameExtensions: str
        markdownHeaderDepth: Union[str, MarkdownHeaderDepth]
        markdownParsingSubmode: Union[str, MarkdownParsingSubmode]
        parsingMode: Union[str, BlobIndexerParsingMode]
        pdfTextRotationAlgorithm: Union[str, BlobIndexerPDFTextRotationAlgorithm]
        queryTimeout: str
        refreshAllAcls: bool


    class azure.search.documents.indexes.types.IndexingSchedule(TypedDict, total=False):
        key "interval": Required[str]
        key "startTime": str
        interval: str
        startTime: str


    class azure.search.documents.indexes.types.InputFieldMappingEntry(TypedDict, total=False):
        key "name": Required[str]
        key "source": str
        key "sourceContext": str
        inputs: list[InputFieldMappingEntry]
        name: str
        source: str
        sourceContext: str


    class azure.search.documents.indexes.types.KeepTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#KeepTokenFilter"]]
        key "keepWords": Required[list[str]]
        key "keepWordsCase": bool
        key "name": Required[str]
        ``@odata.type``: Literal[#KeepTokenFilter]
        keepWords: list[str]
        keepWordsCase: bool
        name: str


    class azure.search.documents.indexes.types.KeyPhraseExtractionSkill(TypedDict):
        key "@odata.type": Required[Literal["#KeyPhraseExtractionSkill"]]
        key "context": str
        key "defaultLanguageCode": Union[str, KeyPhraseExtractionSkillLanguage]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "maxKeyPhraseCount": Optional[int]
        key "modelVersion": Optional[str]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#KeyPhraseExtractionSkill]
        context: str
        defaultLanguageCode: Union[str, KeyPhraseExtractionSkillLanguage]
        description: str
        inputs: list[InputFieldMappingEntry]
        maxKeyPhraseCount: int
        modelVersion: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.KeywordMarkerTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#KeywordMarkerTokenFilter"]]
        key "ignoreCase": bool
        key "keywords": Required[list[str]]
        key "name": Required[str]
        ``@odata.type``: Literal[#KeywordMarkerTokenFilter]
        ignoreCase: bool
        keywords: list[str]
        name: str


    class azure.search.documents.indexes.types.KeywordTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#KeywordTokenizer"]]
        key "bufferSize": int
        key "name": Required[str]
        ``@odata.type``: Literal[#KeywordTokenizer]
        bufferSize: int
        name: str


    class azure.search.documents.indexes.types.KeywordTokenizerV2(TypedDict):
        key "@odata.type": Required[Literal["#KeywordTokenizerV2"]]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#KeywordTokenizerV2]
        maxTokenLength: int
        name: str


    class azure.search.documents.indexes.types.KnowledgeBase(TypedDict):
        key "@odata.etag": str
        key "answerInstructions": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "knowledgeSources": Required[list[KnowledgeSourceReference]]
        key "name": Required[str]
        key "outputMode": Union[str, KnowledgeRetrievalOutputMode]
        key "retrievalInstructions": str
        ``@odata.etag``: str
        answerInstructions: str
        corsOptions: ForwardRef('CorsOptions', module='types')
        description: str
        encryptionKey: SearchResourceEncryptionKey
        knowledgeSources: list[KnowledgeSourceReference]
        models: list[KnowledgeBaseModel]
        name: str
        outputMode: Union[str, KnowledgeRetrievalOutputMode]
        retrievalInstructions: str
        retrievalReasoningEffort: ForwardRef('KnowledgeRetrievalReasoningEffort', module='types')
        retrieveDefaults: ForwardRef('KnowledgeBaseRetrieveDefaults', module='types')
        tags: dict[str, str]
        tools: list[KnowledgeBaseTool]


    class azure.search.documents.indexes.types.KnowledgeBaseAzureOpenAIModel(TypedDict, total=False):
        key "azureOpenAIParameters": Required[AzureOpenAIVectorizerParameters]
        key "kind": Required[Literal[KnowledgeBaseModelKind.AZURE_OPEN_AI]]
        azureOpenAIParameters: AzureOpenAIVectorizerParameters
        kind: Literal[KnowledgeBaseModelKind.AZURE_OPEN_AI]


    class azure.search.documents.indexes.types.KnowledgeBaseInput(TypedDict):
        key "@odata.etag": str
        key "answerInstructions": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "knowledgeSources": Required[list[KnowledgeSourceReference]]
        key "name": Required[str]
        key "outputMode": Union[str, KnowledgeRetrievalOutputMode]
        key "retrievalInstructions": str
        ``@odata.etag``: str
        answerInstructions: str
        corsOptions: ForwardRef('CorsOptions', module='types')
        description: str
        encryptionKey: SearchResourceEncryptionKey
        knowledgeSources: list[KnowledgeSourceReference]
        models: list[KnowledgeBaseModelInput]
        name: str
        outputMode: Union[str, KnowledgeRetrievalOutputMode]
        retrievalInstructions: str
        retrievalReasoningEffort: ForwardRef('KnowledgeRetrievalReasoningEffort', module='types')
        retrieveDefaults: ForwardRef('KnowledgeBaseRetrieveDefaults', module='types')
        tags: dict[str, str]
        tools: list[KnowledgeBaseTool]


    class azure.search.documents.indexes.types.KnowledgeBaseMicrosoftRetriever1Model(TypedDict, total=False):
        key "kind": Required[Literal[KnowledgeBaseModelKind.MICROSOFT_RETRIEVER1]]
        kind: Literal[KnowledgeBaseModelKind.MICROSOFT_RETRIEVER1]


    class azure.search.documents.indexes.types.KnowledgeBaseModel(TypedDict, total=False):
        key "azureOpenAIParameters": Required[AzureOpenAIVectorizerParameters]
        key "kind": Required[Literal[KnowledgeBaseModelKind.AZURE_OPEN_AI]]
        azureOpenAIParameters: AzureOpenAIVectorizerParameters
        kind: Literal[KnowledgeBaseModelKind.AZURE_OPEN_AI]


    class azure.search.documents.indexes.types.KnowledgeBaseModelKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_OPEN_AI = "azureOpenAI"
        MICROSOFT_RETRIEVER1 = "microsoftRetriever1"
        OPEN_AI_COMPATIBLE = "openAICompatible"


    class azure.search.documents.indexes.types.KnowledgeBaseOpenAICompatibleModel(TypedDict, total=False):
        key "kind": Required[Literal[KnowledgeBaseModelKind.OPEN_AI_COMPATIBLE]]
        key "openAICompatibleParameters": Required[KnowledgeBaseOpenAICompatibleParameters]
        kind: Literal[KnowledgeBaseModelKind.OPEN_AI_COMPATIBLE]
        openAICompatibleParameters: KnowledgeBaseOpenAICompatibleParameters


    class azure.search.documents.indexes.types.KnowledgeBaseOpenAICompatibleParameters(TypedDict, total=False):
        key "managedIdentityAudience": str
        key "modelName": Required[Union[str, AzureOpenAIModelName]]
        key "uri": Required[str]
        authIdentity: ForwardRef('SearchIndexerDataIdentity', module='types')
        headers: dict[str, str]
        managedIdentityAudience: str
        modelName: Union[str, AzureOpenAIModelName]
        uri: str


    class azure.search.documents.indexes.types.KnowledgeBaseRetrieveDefaults(TypedDict, total=False):
        key "maxOutputDocuments": int
        key "maxOutputSizeInTokens": int
        key "maxRuntimeInSeconds": int
        maxOutputDocuments: int
        maxOutputSizeInTokens: int
        maxRuntimeInSeconds: int


    class azure.search.documents.indexes.types.KnowledgeBaseTool(TypedDict, total=False):
        key "description": Required[str]
        key "knowledgeSources": Required[list[KnowledgeBaseToolKnowledgeSourceReference]]
        key "name": Required[str]
        description: str
        knowledgeSources: list[KnowledgeBaseToolKnowledgeSourceReference]
        name: str
        retrievalReasoningEffort: ForwardRef('KnowledgeRetrievalReasoningEffort', module='types')
        retrieveDefaults: ForwardRef('KnowledgeBaseRetrieveDefaults', module='types')


    class azure.search.documents.indexes.types.KnowledgeBaseToolKnowledgeSourceReference(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "failOnError": bool
        key "filterAddOn": str
        key "maxOutputDocuments": int
        key "name": Required[str]
        key "rerankerThreshold": float
        alwaysQuerySource: bool
        failOnError: bool
        filterAddOn: str
        maxOutputDocuments: int
        name: str
        rerankerThreshold: float


    class azure.search.documents.indexes.types.KnowledgeSourceGraphExtractionParameters(TypedDict, total=False):
        key "graphName": Required[str]
        key "ontology": Optional[KnowledgeSourceGraphOntology]
        key "pageDegreeOfParallelism": int
        graphName: str
        grounding: ForwardRef('KnowledgeSourceGraphGrounding', module='types')
        ontology: KnowledgeSourceGraphOntology
        pageDegreeOfParallelism: int


    class azure.search.documents.indexes.types.KnowledgeSourceGraphGrounding(TypedDict, total=False):
        key "kind": Union[str, KnowledgeSourceGraphGroundingSourceKind]
        index: ForwardRef('KnowledgeSourceGraphGroundingIndex', module='types')
        kind: Union[str, KnowledgeSourceGraphGroundingSourceKind]


    class azure.search.documents.indexes.types.KnowledgeSourceGraphGroundingIndex(TypedDict, total=False):
        key "indexName": Required[str]
        key "vectorFieldName": str
        indexName: str
        vectorFieldName: str


    class azure.search.documents.indexes.types.KnowledgeSourceGraphOntology(TypedDict, total=False):
        key "kind": Required[Union[str, KnowledgeSourceGraphOntologySourceKind]]
        key "name": str
        key "value": Required[str]
        kind: Union[str, KnowledgeSourceGraphOntologySourceKind]
        name: str
        value: str


    class azure.search.documents.indexes.types.KnowledgeSourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_BLOB = "azureBlob"
        FABRIC_DATA_AGENT = "fabricDataAgent"
        FABRIC_ONTOLOGY = "fabricOntology"
        FILE = "file"
        INDEXED_ONELAKE = "indexedOneLake"
        INDEXED_SHARE_POINT = "indexedSharePoint"
        INDEXED_SQL = "indexedSql"
        MCP_SERVER = "mcpServer"
        REMOTE_SHARE_POINT = "remoteSharePoint"
        SEARCH_INDEX = "searchIndex"
        WEB = "web"
        WORK_IQ = "workIQ"


    class azure.search.documents.indexes.types.KnowledgeSourceReference(TypedDict, total=False):
        key "enableFreshness": bool
        key "enableImageServing": bool
        key "name": Required[str]
        enableFreshness: bool
        enableImageServing: bool
        name: str


    class azure.search.documents.indexes.types.LanguageDetectionSkill(TypedDict):
        key "@odata.type": Required[Literal["#LanguageDetectionSkill"]]
        key "context": str
        key "defaultCountryHint": Optional[str]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "modelVersion": Optional[str]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#LanguageDetectionSkill]
        context: str
        defaultCountryHint: str
        description: str
        inputs: list[InputFieldMappingEntry]
        modelVersion: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.LengthTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#LengthTokenFilter"]]
        key "max": int
        key "min": int
        key "name": Required[str]
        ``@odata.type``: Literal[#LengthTokenFilter]
        max: int
        min: int
        name: str


    class azure.search.documents.indexes.types.LexicalNormalizer(TypedDict):
        key "@odata.type": Required[Literal["#CustomNormalizer"]]
        key "name": Required[str]
        ``@odata.type``: Literal[#CustomNormalizer]
        charFilters: list[Union[str, CharFilterName]]
        name: str
        tokenFilters: list[Union[str, TokenFilterName]]


    class azure.search.documents.indexes.types.LimitTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#LimitTokenFilter"]]
        key "consumeAllTokens": bool
        key "maxTokenCount": int
        key "name": Required[str]
        ``@odata.type``: Literal[#LimitTokenFilter]
        consumeAllTokens: bool
        maxTokenCount: int
        name: str


    class azure.search.documents.indexes.types.LuceneStandardAnalyzer(TypedDict):
        key "@odata.type": Required[Literal["#StandardAnalyzer"]]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#StandardAnalyzer]
        maxTokenLength: int
        name: str
        stopwords: list[str]


    class azure.search.documents.indexes.types.LuceneStandardTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#StandardTokenizer"]]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#StandardTokenizer]
        maxTokenLength: int
        name: str


    class azure.search.documents.indexes.types.LuceneStandardTokenizerV2(TypedDict):
        key "@odata.type": Required[Literal["#StandardTokenizerV2"]]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#StandardTokenizerV2]
        maxTokenLength: int
        name: str


    class azure.search.documents.indexes.types.MagnitudeScoringFunction(TypedDict, total=False):
        key "boost": Required[float]
        key "fieldName": Required[str]
        key "interpolation": Union[str, ScoringFunctionInterpolation]
        key "magnitude": Required[MagnitudeScoringParameters]
        key "type": Required[Literal["magnitude"]]
        boost: float
        fieldName: str
        interpolation: Union[str, ScoringFunctionInterpolation]
        magnitude: MagnitudeScoringParameters
        type: Literal[magnitude]


    class azure.search.documents.indexes.types.MagnitudeScoringParameters(TypedDict, total=False):
        key "boostingRangeEnd": Required[float]
        key "boostingRangeStart": Required[float]
        key "constantBoostBeyondRange": bool
        boostingRangeEnd: float
        boostingRangeStart: float
        constantBoostBeyondRange: bool


    class azure.search.documents.indexes.types.MappingCharFilter(TypedDict):
        key "@odata.type": Required[Literal["#MappingCharFilter"]]
        key "mappings": Required[list[str]]
        key "name": Required[str]
        ``@odata.type``: Literal[#MappingCharFilter]
        mappings: list[str]
        name: str


    class azure.search.documents.indexes.types.McpServerAuthenticationKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FOUNDRY_CONNECTION = "foundryConnection"
        STORED_HEADERS = "storedHeaders"


    class azure.search.documents.indexes.types.McpServerAutoOutputParsing(TypedDict, total=False):
        key "kind": Required[Literal[McpServerOutputParsingKind.AUTO]]
        kind: Literal[McpServerOutputParsingKind.AUTO]


    class azure.search.documents.indexes.types.McpServerFoundryConnectionAuthentication(TypedDict, total=False):
        key "foundryConnectionParameters": Required[McpServerFoundryConnectionParameters]
        key "kind": Required[Literal[McpServerAuthenticationKind.FOUNDRY_CONNECTION]]
        foundryConnectionParameters: McpServerFoundryConnectionParameters
        kind: Literal[McpServerAuthenticationKind.FOUNDRY_CONNECTION]


    class azure.search.documents.indexes.types.McpServerFoundryConnectionParameters(TypedDict, total=False):
        key "connectionId": str
        connectionId: str


    class azure.search.documents.indexes.types.McpServerHeaders(TypedDict, total=False):


    class azure.search.documents.indexes.types.McpServerJsonOutputParsing(TypedDict, total=False):
        key "jsonParameters": Required[McpServerOutputParsingJsonParameters]
        key "kind": Required[Literal[McpServerOutputParsingKind.JSON]]
        jsonParameters: McpServerOutputParsingJsonParameters
        kind: Literal[McpServerOutputParsingKind.JSON]


    class azure.search.documents.indexes.types.McpServerKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "kind": Required[Literal[KnowledgeSourceKind.MCP_SERVER]]
        key "mcpServerParameters": Required[McpServerKnowledgeSourceParameters]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.MCP_SERVER]
        mcpServerParameters: McpServerKnowledgeSourceParameters
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.McpServerKnowledgeSourceParameters(TypedDict, total=False):
        key "serverURL": Required[str]
        key "tools": Required[list[McpServerTool]]
        authentication: ForwardRef('McpServerAuthentication', module='types')
        serverURL: str
        tools: list[McpServerTool]


    class azure.search.documents.indexes.types.McpServerNoneOutputParsing(TypedDict, total=False):
        key "kind": Required[Literal[McpServerOutputParsingKind.NONE]]
        kind: Literal[McpServerOutputParsingKind.NONE]


    class azure.search.documents.indexes.types.McpServerOutputParsingJsonParameters(TypedDict, total=False):
        key "documentsPath": Required[str]
        key "includeContext": bool
        documentsPath: str
        includeContext: bool


    class azure.search.documents.indexes.types.McpServerOutputParsingKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        JSON = "json"
        NONE = "none"
        SPLIT = "split"


    class azure.search.documents.indexes.types.McpServerOutputParsingSplitParameters(TypedDict, total=False):
        key "defaultLanguageCode": Union[str, SplitSkillLanguage]
        key "maximumPageLength": int
        key "maximumPagesToTake": int
        key "pageOverlapLength": int
        key "textSplitMode": Union[str, TextSplitMode]
        defaultLanguageCode: Union[str, SplitSkillLanguage]
        maximumPageLength: int
        maximumPagesToTake: int
        pageOverlapLength: int
        textSplitMode: Union[str, TextSplitMode]


    class azure.search.documents.indexes.types.McpServerSplitOutputParsing(TypedDict, total=False):
        key "kind": Required[Literal[McpServerOutputParsingKind.SPLIT]]
        kind: Literal[McpServerOutputParsingKind.SPLIT]
        splitParameters: ForwardRef('McpServerOutputParsingSplitParameters', module='types')


    class azure.search.documents.indexes.types.McpServerStoredHeadersAuthentication(TypedDict, total=False):
        key "kind": Required[Literal[McpServerAuthenticationKind.STORED_HEADERS]]
        key "storedHeadersParameters": Required[McpServerStoredHeadersParameters]
        kind: Literal[McpServerAuthenticationKind.STORED_HEADERS]
        storedHeadersParameters: McpServerStoredHeadersParameters


    class azure.search.documents.indexes.types.McpServerStoredHeadersParameters(TypedDict, total=False):
        headers: ForwardRef('McpServerHeaders', module='types')


    class azure.search.documents.indexes.types.McpServerTool(TypedDict, total=False):
        key "maxOutputTokens": int
        key "name": str
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        maxOutputTokens: int
        name: str
        outputParsing: ForwardRef('McpServerOutputParsing', module='types')
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.MergeSkill(TypedDict):
        key "@odata.type": Required[Literal["#MergeSkill"]]
        key "context": str
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "insertPostTag": str
        key "insertPreTag": str
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#MergeSkill]
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        insertPostTag: str
        insertPreTag: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.MicrosoftLanguageStemmingTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#MicrosoftLanguageStemmingTokenizer"]]
        key "isSearchTokenizer": bool
        key "language": Union[str, MicrosoftStemmingTokenizerLanguage]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#MicrosoftLanguageStemmingTokenizer]
        isSearchTokenizer: bool
        language: Union[str, MicrosoftStemmingTokenizerLanguage]
        maxTokenLength: int
        name: str


    class azure.search.documents.indexes.types.MicrosoftLanguageTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#MicrosoftLanguageTokenizer"]]
        key "isSearchTokenizer": bool
        key "language": Union[str, MicrosoftTokenizerLanguage]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#MicrosoftLanguageTokenizer]
        isSearchTokenizer: bool
        language: Union[str, MicrosoftTokenizerLanguage]
        maxTokenLength: int
        name: str


    class azure.search.documents.indexes.types.NGramTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#NGramTokenFilter"]]
        key "maxGram": int
        key "minGram": int
        key "name": Required[str]
        ``@odata.type``: Literal[#NGramTokenFilter]
        maxGram: int
        minGram: int
        name: str


    class azure.search.documents.indexes.types.NGramTokenFilterV2(TypedDict):
        key "@odata.type": Required[Literal["#NGramTokenFilterV2"]]
        key "maxGram": int
        key "minGram": int
        key "name": Required[str]
        ``@odata.type``: Literal[#NGramTokenFilterV2]
        maxGram: int
        minGram: int
        name: str


    class azure.search.documents.indexes.types.NGramTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#NGramTokenizer"]]
        key "maxGram": int
        key "minGram": int
        key "name": Required[str]
        ``@odata.type``: Literal[#NGramTokenizer]
        maxGram: int
        minGram: int
        name: str
        tokenChars: list[Union[str, TokenCharacterKind]]


    class azure.search.documents.indexes.types.NativeBlobSoftDeleteDeletionDetectionPolicy(TypedDict):
        key "@odata.type": Required[Literal["#NativeBlobSoftDeleteDeletionDetectionPolicy"]]
        ``@odata.type``: Literal[#NativeBlobSoftDeleteDeletionDetectionPolicy]


    class azure.search.documents.indexes.types.OcrSkill(TypedDict):
        key "@odata.type": Required[Literal["#OcrSkill"]]
        key "context": str
        key "defaultLanguageCode": Union[str, OcrSkillLanguage]
        key "description": str
        key "detectOrientation": bool
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "lineEnding": Union[str, OcrLineEnding]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#OcrSkill]
        context: str
        defaultLanguageCode: Union[str, OcrSkillLanguage]
        description: str
        detectOrientation: bool
        inputs: list[InputFieldMappingEntry]
        lineEnding: Union[str, OcrLineEnding]
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.OneLakeSecuritySource(TypedDict, total=False):
        key "fabricWorkspaceId": Required[str]
        key "lakehouseId": Required[str]
        fabricWorkspaceId: str
        lakehouseId: str


    class azure.search.documents.indexes.types.OpenAICompatibleVectorizer(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchVectorizerKind.OPEN_AI_COMPATIBLE]]
        key "name": Required[str]
        key "openAICompatibleParameters": Required[OpenAICompatibleVectorizerParameters]
        kind: Literal[VectorSearchVectorizerKind.OPEN_AI_COMPATIBLE]
        name: str
        openAICompatibleParameters: OpenAICompatibleVectorizerParameters


    class azure.search.documents.indexes.types.OpenAICompatibleVectorizerParameters(TypedDict, total=False):
        key "dimensions": int
        key "managedIdentityAudience": str
        key "modelName": Required[Union[str, AzureOpenAIModelName]]
        key "uri": Required[str]
        authIdentity: ForwardRef('SearchIndexerDataIdentity', module='types')
        dimensions: int
        headers: dict[str, str]
        managedIdentityAudience: str
        modelName: Union[str, AzureOpenAIModelName]
        uri: str


    class azure.search.documents.indexes.types.OutputFieldMappingEntry(TypedDict, total=False):
        key "name": Required[str]
        key "targetName": str
        name: str
        targetName: str


    class azure.search.documents.indexes.types.PIIDetectionSkill(TypedDict):
        key "@odata.type": Required[Literal["#PIIDetectionSkill"]]
        key "context": str
        key "defaultLanguageCode": Optional[str]
        key "description": str
        key "domain": Optional[str]
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "maskingCharacter": str
        key "maskingMode": Union[str, PIIDetectionSkillMaskingMode]
        key "minimumPrecision": float
        key "modelVersion": Optional[str]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#PIIDetectionSkill]
        context: str
        defaultLanguageCode: str
        description: str
        domain: str
        inputs: list[InputFieldMappingEntry]
        maskingCharacter: str
        maskingMode: Union[str, PIIDetectionSkillMaskingMode]
        minimumPrecision: float
        modelVersion: str
        name: str
        outputs: list[OutputFieldMappingEntry]
        piiCategories: list[str]


    class azure.search.documents.indexes.types.PathHierarchyTokenizerV2(TypedDict):
        key "@odata.type": Required[Literal["#PathHierarchyTokenizerV2"]]
        key "delimiter": str
        key "maxTokenLength": int
        key "name": Required[str]
        key "replacement": str
        key "reverse": bool
        key "skip": int
        ``@odata.type``: Literal[#PathHierarchyTokenizerV2]
        delimiter: str
        maxTokenLength: int
        name: str
        replacement: str
        reverse: bool
        skip: int


    class azure.search.documents.indexes.types.PatternAnalyzer(TypedDict):
        key "@odata.type": Required[Literal["#PatternAnalyzer"]]
        key "lowercase": bool
        key "name": Required[str]
        key "pattern": str
        ``@odata.type``: Literal[#PatternAnalyzer]
        flags: list[Union[str, RegexFlags]]
        lowercase: bool
        name: str
        pattern: str
        stopwords: list[str]


    class azure.search.documents.indexes.types.PatternCaptureTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#PatternCaptureTokenFilter"]]
        key "name": Required[str]
        key "patterns": Required[list[str]]
        key "preserveOriginal": bool
        ``@odata.type``: Literal[#PatternCaptureTokenFilter]
        name: str
        patterns: list[str]
        preserveOriginal: bool


    class azure.search.documents.indexes.types.PatternReplaceCharFilter(TypedDict):
        key "@odata.type": Required[Literal["#PatternReplaceCharFilter"]]
        key "name": Required[str]
        key "pattern": Required[str]
        key "replacement": Required[str]
        ``@odata.type``: Literal[#PatternReplaceCharFilter]
        name: str
        pattern: str
        replacement: str


    class azure.search.documents.indexes.types.PatternReplaceTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#PatternReplaceTokenFilter"]]
        key "name": Required[str]
        key "pattern": Required[str]
        key "replacement": Required[str]
        ``@odata.type``: Literal[#PatternReplaceTokenFilter]
        name: str
        pattern: str
        replacement: str


    class azure.search.documents.indexes.types.PatternTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#PatternTokenizer"]]
        key "group": int
        key "name": Required[str]
        key "pattern": str
        ``@odata.type``: Literal[#PatternTokenizer]
        flags: list[Union[str, RegexFlags]]
        group: int
        name: str
        pattern: str


    class azure.search.documents.indexes.types.PhoneticTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#PhoneticTokenFilter"]]
        key "encoder": Union[str, PhoneticEncoder]
        key "name": Required[str]
        key "replace": bool
        ``@odata.type``: Literal[#PhoneticTokenFilter]
        encoder: Union[str, PhoneticEncoder]
        name: str
        replace: bool


    class azure.search.documents.indexes.types.RandomScoringFunction(TypedDict, total=False):
        key "interpolation": Union[str, ScoringFunctionInterpolation]
        key "type": Required[Literal["random"]]
        interpolation: Union[str, ScoringFunctionInterpolation]
        random: ForwardRef('RandomScoringParameters', module='types')
        type: Literal[random]


    class azure.search.documents.indexes.types.RandomScoringParameters(TypedDict, total=False):
        key "seedParameter": Required[str]
        seedParameter: str


    class azure.search.documents.indexes.types.RemoteSharePointKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "kind": Required[Literal[KnowledgeSourceKind.REMOTE_SHARE_POINT]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.REMOTE_SHARE_POINT]
        name: str
        remoteSharePointParameters: ForwardRef('RemoteSharePointKnowledgeSourceParameters', module='types')
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.indexes.types.RemoteSharePointKnowledgeSourceParameters(TypedDict, total=False):
        key "containerTypeId": str
        key "filterExpression": str
        containerTypeId: str
        filterExpression: str
        resourceMetadata: list[str]


    class azure.search.documents.indexes.types.RescoringOptions(TypedDict, total=False):
        key "defaultOversampling": Optional[float]
        key "enableRescoring": Optional[bool]
        key "rescoreStorageMethod": Optional[Union[str, VectorSearchCompressionRescoreStorageMethod]]
        defaultOversampling: float
        enableRescoring: bool
        rescoreStorageMethod: Union[str, VectorSearchCompressionRescoreStorageMethod]


    class azure.search.documents.indexes.types.ScalarQuantizationCompression(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchCompressionKind.SCALAR_QUANTIZATION]]
        key "name": Required[str]
        key "rescoringOptions": Optional[RescoringOptions]
        key "truncationDimension": Optional[int]
        kind: Literal[VectorSearchCompressionKind.SCALAR_QUANTIZATION]
        name: str
        rescoringOptions: RescoringOptions
        scalarQuantizationParameters: ForwardRef('ScalarQuantizationParameters', module='types')
        truncationDimension: int


    class azure.search.documents.indexes.types.ScalarQuantizationParameters(TypedDict, total=False):
        key "quantizedDataType": Optional[Union[str, VectorSearchCompressionTarget]]
        quantizedDataType: Union[str, VectorSearchCompressionTarget]


    class azure.search.documents.indexes.types.ScoringProfile(TypedDict, total=False):
        key "functionAggregation": Union[str, ScoringFunctionAggregation]
        key "name": Required[str]
        key "text": Optional[TextWeights]
        functionAggregation: Union[str, ScoringFunctionAggregation]
        functions: list[ScoringFunction]
        name: str
        text: TextWeights


    class azure.search.documents.indexes.types.ScoringProfileInput(TypedDict, total=False):
        key "functionAggregation": Union[str, ScoringFunctionAggregation]
        key "name": Required[str]
        key "text": Optional[TextWeights]
        functionAggregation: Union[str, ScoringFunctionAggregation]
        functions: list[ScoringFunctionInput]
        name: str
        text: TextWeights


    class azure.search.documents.indexes.types.SearchAlias(TypedDict):
        key "@odata.etag": str
        key "indexes": Required[list[str]]
        key "name": Required[str]
        ``@odata.etag``: str
        indexes: list[str]
        name: str


    class azure.search.documents.indexes.types.SearchField(TypedDict, total=False):
        key "analyzer": Optional[Union[str, LexicalAnalyzerName]]
        key "dimensions": int
        key "facetable": bool
        key "filterable": bool
        key "indexAnalyzer": Optional[Union[str, LexicalAnalyzerName]]
        key "key": bool
        key "name": Required[str]
        key "normalizer": Optional[Union[str, LexicalNormalizerName]]
        key "organizationAccessExpiration": bool
        key "permissionFilter": Optional[Union[str, PermissionFilter]]
        key "retrievable": bool
        key "searchAnalyzer": Optional[Union[str, LexicalAnalyzerName]]
        key "searchable": bool
        key "sensitivityLabelId": bool
        key "sensitivityLabelName": bool
        key "sharepointSiteUrl": bool
        key "sortable": bool
        key "sourceDocumentId": bool
        key "stored": bool
        key "topicGraphProfile": str
        key "type": Required[Union[str, SearchFieldDataType]]
        key "vectorEncoding": Optional[Union[str, VectorEncodingFormat]]
        key "vectorSearchProfile": Optional[str]
        analyzer: Union[str, LexicalAnalyzerName]
        dimensions: int
        facetable: bool
        fields: list[SearchField]
        filterable: bool
        indexAnalyzer: Union[str, LexicalAnalyzerName]
        key: bool
        name: str
        normalizer: Union[str, LexicalNormalizerName]
        organizationAccessExpiration: bool
        permissionFilter: Union[str, PermissionFilter]
        retrievable: bool
        searchAnalyzer: Union[str, LexicalAnalyzerName]
        searchable: bool
        sensitivityLabelId: bool
        sensitivityLabelName: bool
        sharepointSiteUrl: bool
        sortable: bool
        sourceDocumentId: bool
        stored: bool
        synonymMaps: list[str]
        topicGraphProfile: str
        type: Union[str, SearchFieldDataType]
        vectorEncoding: Union[str, VectorEncodingFormat]
        vectorSearchProfile: str


    class azure.search.documents.indexes.types.SearchIndex(TypedDict):
        key "@odata.etag": str
        key "corsOptions": Optional[CorsOptions]
        key "defaultScoringProfile": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "fields": Required[list[SearchField]]
        key "name": Required[str]
        key "permissionFilterOption": Optional[Union[str, SearchIndexPermissionFilterOption]]
        key "purviewEnabled": Optional[bool]
        key "semantic": Optional[SemanticSearch]
        key "vectorSearch": Optional[VectorSearch]
        ``@odata.etag``: str
        analyzers: list[LexicalAnalyzer]
        charFilters: list[CharFilter]
        corsOptions: CorsOptions
        defaultScoringProfile: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        fields: list[SearchField]
        graphProfile: ForwardRef('GraphProfile', module='types')
        name: str
        normalizers: list[LexicalNormalizer]
        oneLakeSecuritySource: ForwardRef('OneLakeSecuritySource', module='types')
        permissionFilterOption: Union[str, SearchIndexPermissionFilterOption]
        purviewEnabled: bool
        scoringProfiles: list[ScoringProfile]
        semantic: SemanticSearch
        sharePointConnectorAppRegistration: ForwardRef('SharePointConnectorAppRegistration', module='types')
        similarity: ForwardRef('SimilarityAlgorithm', module='types')
        suggesters: list[SearchSuggester]
        tokenFilters: list[TokenFilter]
        tokenizers: list[LexicalTokenizer]
        vectorSearch: VectorSearch


    class azure.search.documents.indexes.types.SearchIndexFieldReference(TypedDict, total=False):
        key "name": Required[str]
        name: str


    class azure.search.documents.indexes.types.SearchIndexInput(TypedDict):
        key "@odata.etag": str
        key "corsOptions": Optional[CorsOptions]
        key "defaultScoringProfile": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "fields": Required[list[SearchField]]
        key "name": Required[str]
        key "permissionFilterOption": Optional[Union[str, SearchIndexPermissionFilterOption]]
        key "purviewEnabled": Optional[bool]
        key "semantic": Optional[SemanticSearch]
        key "vectorSearch": Optional[VectorSearch]
        ``@odata.etag``: str
        analyzers: list[LexicalAnalyzer]
        charFilters: list[CharFilter]
        corsOptions: CorsOptions
        defaultScoringProfile: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        fields: list[SearchField]
        graphProfile: ForwardRef('GraphProfile', module='types')
        name: str
        normalizers: list[LexicalNormalizer]
        oneLakeSecuritySource: ForwardRef('OneLakeSecuritySource', module='types')
        permissionFilterOption: Union[str, SearchIndexPermissionFilterOption]
        purviewEnabled: bool
        scoringProfiles: list[ScoringProfileInput]
        semantic: SemanticSearch
        sharePointConnectorAppRegistration: ForwardRef('SharePointConnectorAppRegistration', module='types')
        similarity: ForwardRef('SimilarityAlgorithm', module='types')
        suggesters: list[SearchSuggester]
        tokenFilters: list[TokenFilter]
        tokenizers: list[LexicalTokenizer]
        vectorSearch: VectorSearch


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "kind": Required[Literal[KnowledgeSourceKind.SEARCH_INDEX]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        key "searchIndexParameters": Required[SearchIndexKnowledgeSourceParameters]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.SEARCH_INDEX]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]
        searchIndexParameters: SearchIndexKnowledgeSourceParameters


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSourceBoostKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FIELD_VALUE = "fieldValue"
        MULTI_WORD_EXPRESSION = "multiWordExpression"


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSourceFieldValueBoost(TypedDict, total=False):
        key "boost": Required[float]
        key "boostInstructions": str
        key "field": Required[str]
        key "kind": Required[Literal[SearchIndexKnowledgeSourceBoostKind.FIELD_VALUE]]
        boost: float
        boostInstructions: str
        field: str
        fieldValues: list[str]
        kind: Literal[SearchIndexKnowledgeSourceBoostKind.FIELD_VALUE]


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSourceFilterHint(TypedDict, total=False):
        key "field": Required[str]
        key "filterInstructions": str
        autoConfiguration: ForwardRef('SearchIndexKnowledgeSourceFilterHintAutoConfiguration', module='types')
        field: str
        fieldValues: list[str]
        filterInstructions: str


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSourceFilterHintAutoConfiguration(TypedDict, total=False):
        key "cacheTtl": int
        key "maxFacetValueCount": int
        cacheTtl: int
        maxFacetValueCount: int


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSourceMultiWordExpressionBoost(TypedDict, total=False):
        key "boost": Required[float]
        key "boostInstructions": str
        key "kind": Required[Literal[SearchIndexKnowledgeSourceBoostKind.MULTI_WORD_EXPRESSION]]
        boost: float
        boostInstructions: str
        fieldValues: list[str]
        kind: Literal[SearchIndexKnowledgeSourceBoostKind.MULTI_WORD_EXPRESSION]


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSourceParameters(TypedDict, total=False):
        key "baseFilter": str
        key "searchIndexName": Required[str]
        key "semanticConfigurationName": str
        baseFilter: str
        queryHints: ForwardRef('SearchIndexKnowledgeSourceQueryHints', module='types')
        searchFields: list[SearchIndexFieldReference]
        searchIndexName: str
        semanticConfigurationName: str
        sourceDataFields: list[SearchIndexFieldReference]
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')


    class azure.search.documents.indexes.types.SearchIndexKnowledgeSourceQueryHints(TypedDict, total=False):
        boosts: list[SearchIndexKnowledgeSourceBoost]
        filters: list[SearchIndexKnowledgeSourceFilterHint]


    class azure.search.documents.indexes.types.SearchIndexer(TypedDict):
        key "@odata.etag": str
        key "cache": Optional[SearchIndexerCache]
        key "dataSourceName": Required[str]
        key "description": str
        key "disabled": Optional[bool]
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "name": Required[str]
        key "parameters": Optional[IndexingParameters]
        key "schedule": Optional[IndexingSchedule]
        key "skillsetName": str
        key "targetIndexName": Required[str]
        ``@odata.etag``: str
        cache: SearchIndexerCache
        dataSourceName: str
        description: str
        disabled: bool
        encryptionKey: SearchResourceEncryptionKey
        fieldMappings: list[FieldMapping]
        name: str
        outputFieldMappings: list[FieldMapping]
        parameters: IndexingParameters
        schedule: IndexingSchedule
        skillsetName: str
        targetIndexName: str


    class azure.search.documents.indexes.types.SearchIndexerCache(TypedDict, total=False):
        key "enableReprocessing": Optional[bool]
        key "id": str
        key "identity": Optional[SearchIndexerDataIdentity]
        key "storageConnectionString": str
        enableReprocessing: bool
        id: str
        identity: SearchIndexerDataIdentity
        storageConnectionString: str


    class azure.search.documents.indexes.types.SearchIndexerDataContainer(TypedDict, total=False):
        key "name": Required[str]
        key "query": str
        name: str
        query: str


    class azure.search.documents.indexes.types.SearchIndexerDataNoneIdentity(TypedDict):
        key "@odata.type": Required[Literal["#DataNoneIdentity"]]
        ``@odata.type``: Literal[#DataNoneIdentity]


    class azure.search.documents.indexes.types.SearchIndexerDataSourceConnection(TypedDict):
        key "@odata.etag": str
        key "container": Required[SearchIndexerDataContainer]
        key "credentials": Required[DataSourceCredentials]
        key "dataChangeDetectionPolicy": Optional[DataChangeDetectionPolicy]
        key "dataDeletionDetectionPolicy": Optional[DataDeletionDetectionPolicy]
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "identity": Optional[SearchIndexerDataIdentity]
        key "indexerPermissionOptions": Optional[list[Union[str, IndexerPermissionOption]]]
        key "name": Required[str]
        key "subType": str
        key "type": Required[Union[str, SearchIndexerDataSourceType]]
        ``@odata.etag``: str
        container: SearchIndexerDataContainer
        credentials: DataSourceCredentials
        dataChangeDetectionPolicy: DataChangeDetectionPolicy
        dataDeletionDetectionPolicy: DataDeletionDetectionPolicy
        description: str
        encryptionKey: SearchResourceEncryptionKey
        identity: SearchIndexerDataIdentity
        indexerPermissionOptions: list[Union[str, IndexerPermissionOption]]
        name: str
        subType: str
        type: Union[str, SearchIndexerDataSourceType]


    class azure.search.documents.indexes.types.SearchIndexerDataUserAssignedIdentity(TypedDict):
        key "@odata.type": Required[Literal["#DataUserAssignedIdentity"]]
        key "federatedIdentityClientId": str
        key "userAssignedIdentity": Required[str]
        ``@odata.type``: Literal[#DataUserAssignedIdentity]
        federatedIdentityClientId: str
        userAssignedIdentity: str


    class azure.search.documents.indexes.types.SearchIndexerIndexProjection(TypedDict, total=False):
        key "selectors": Required[list[SearchIndexerIndexProjectionSelector]]
        parameters: ForwardRef('SearchIndexerIndexProjectionsParameters', module='types')
        selectors: list[SearchIndexerIndexProjectionSelector]


    class azure.search.documents.indexes.types.SearchIndexerIndexProjectionSelector(TypedDict, total=False):
        key "mappings": Required[list[InputFieldMappingEntry]]
        key "parentKeyFieldName": Required[str]
        key "sourceContext": Required[str]
        key "targetIndexName": Required[str]
        mappings: list[InputFieldMappingEntry]
        parentKeyFieldName: str
        sourceContext: str
        targetIndexName: str


    class azure.search.documents.indexes.types.SearchIndexerIndexProjectionsParameters(TypedDict, total=False):
        key "projectionMode": Union[str, IndexProjectionMode]
        projectionMode: Union[str, IndexProjectionMode]


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStore(TypedDict, total=False):
        key "identity": Optional[SearchIndexerDataIdentity]
        key "projections": Required[list[SearchIndexerKnowledgeStoreProjection]]
        key "storageConnectionString": Required[str]
        identity: SearchIndexerDataIdentity
        parameters: ForwardRef('SearchIndexerKnowledgeStoreParameters', module='types')
        projections: list[SearchIndexerKnowledgeStoreProjection]
        storageConnectionString: str


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStoreBlobProjectionSelector(SearchIndexerKnowledgeStoreProjectionSelector):
        key "generatedKeyName": str
        key "referenceKeyName": str
        key "source": str
        key "sourceContext": str
        key "storageContainer": Required[str]
        generatedKeyName: str
        inputs: list[InputFieldMappingEntry]
        referenceKeyName: str
        source: str
        sourceContext: str
        storageContainer: str


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStoreFileProjectionSelector(SearchIndexerKnowledgeStoreBlobProjectionSelector):
        key "generatedKeyName": str
        key "referenceKeyName": str
        key "source": str
        key "sourceContext": str
        key "storageContainer": Required[str]
        generatedKeyName: str
        inputs: list[InputFieldMappingEntry]
        referenceKeyName: str
        source: str
        sourceContext: str
        storageContainer: str


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStoreObjectProjectionSelector(SearchIndexerKnowledgeStoreBlobProjectionSelector):
        key "generatedKeyName": str
        key "referenceKeyName": str
        key "source": str
        key "sourceContext": str
        key "storageContainer": Required[str]
        generatedKeyName: str
        inputs: list[InputFieldMappingEntry]
        referenceKeyName: str
        source: str
        sourceContext: str
        storageContainer: str


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStoreParameters(TypedDict, total=False):
        key "synthesizeGeneratedKeyName": bool
        synthesizeGeneratedKeyName: bool


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStoreProjection(TypedDict, total=False):
        files: list[SearchIndexerKnowledgeStoreFileProjectionSelector]
        objects: list[SearchIndexerKnowledgeStoreObjectProjectionSelector]
        tables: list[SearchIndexerKnowledgeStoreTableProjectionSelector]


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStoreProjectionSelector(TypedDict, total=False):
        key "generatedKeyName": str
        key "referenceKeyName": str
        key "source": str
        key "sourceContext": str
        generatedKeyName: str
        inputs: list[InputFieldMappingEntry]
        referenceKeyName: str
        source: str
        sourceContext: str


    class azure.search.documents.indexes.types.SearchIndexerKnowledgeStoreTableProjectionSelector(TypedDict, total=False):
        key "generatedKeyName": Required[str]
        key "referenceKeyName": str
        key "source": str
        key "sourceContext": str
        key "tableName": Required[str]
        generatedKeyName: str
        inputs: list[InputFieldMappingEntry]
        referenceKeyName: str
        source: str
        sourceContext: str
        tableName: str


    class azure.search.documents.indexes.types.SearchIndexerSkillset(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "name": Required[str]
        key "skills": Required[list[SearchIndexerSkill]]
        ``@odata.etag``: str
        cognitiveServices: ForwardRef('CognitiveServicesAccount', module='types')
        description: str
        encryptionKey: SearchResourceEncryptionKey
        indexProjections: ForwardRef('SearchIndexerIndexProjection', module='types')
        knowledgeStore: ForwardRef('SearchIndexerKnowledgeStore', module='types')
        name: str
        skills: list[SearchIndexerSkill]


    class azure.search.documents.indexes.types.SearchResourceEncryptionKey(TypedDict, total=False):
        key "identity": Optional[SearchIndexerDataIdentity]
        key "isServiceLevelKey": bool
        key "keyVaultKeyName": Required[str]
        key "keyVaultKeyVersion": str
        key "keyVaultUri": Required[str]
        accessCredentials: ForwardRef('AzureActiveDirectoryApplicationCredentials', module='types')
        identity: SearchIndexerDataIdentity
        isServiceLevelKey: bool
        keyVaultKeyName: str
        keyVaultKeyVersion: str
        keyVaultUri: str


    class azure.search.documents.indexes.types.SearchSuggester(TypedDict, total=False):
        key "name": Required[str]
        key "searchMode": Required[Literal["analyzingInfixMatching"]]
        key "sourceFields": Required[list[str]]
        name: str
        searchMode: Literal[analyzingInfixMatching]
        sourceFields: list[str]


    class azure.search.documents.indexes.types.SemanticConfiguration(TypedDict, total=False):
        key "flightingOptIn": bool
        key "name": Required[str]
        key "prioritizedFields": Required[SemanticPrioritizedFields]
        key "rankingOrder": Optional[Union[str, RankingOrder]]
        flightingOptIn: bool
        name: str
        prioritizedFields: SemanticPrioritizedFields
        rankingOrder: Union[str, RankingOrder]


    class azure.search.documents.indexes.types.SemanticField(TypedDict, total=False):
        key "fieldName": Required[str]
        fieldName: str


    class azure.search.documents.indexes.types.SemanticPrioritizedFields(TypedDict, total=False):
        prioritizedContentFields: list[SemanticField]
        prioritizedKeywordsFields: list[SemanticField]
        titleField: ForwardRef('SemanticField', module='types')


    class azure.search.documents.indexes.types.SemanticSearch(TypedDict, total=False):
        key "defaultConfiguration": str
        configurations: list[SemanticConfiguration]
        defaultConfiguration: str


    class azure.search.documents.indexes.types.SentimentSkillV3(TypedDict):
        key "@odata.type": Required[Literal["#SentimentSkill"]]
        key "context": str
        key "defaultLanguageCode": Optional[Union[str, SentimentSkillLanguage]]
        key "description": str
        key "includeOpinionMining": bool
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "modelVersion": Optional[str]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#SentimentSkill]
        context: str
        defaultLanguageCode: Union[str, SentimentSkillLanguage]
        description: str
        includeOpinionMining: bool
        inputs: list[InputFieldMappingEntry]
        modelVersion: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.ShaperSkill(TypedDict):
        key "@odata.type": Required[Literal["#ShaperSkill"]]
        key "context": str
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#ShaperSkill]
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.SharePointConnectorAppRegistration(TypedDict, total=False):
        key "applicationId": Required[str]
        key "federatedCredentialId": Required[str]
        key "tenantId": str
        applicationId: str
        federatedCredentialId: str
        tenantId: str


    class azure.search.documents.indexes.types.ShingleTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#ShingleTokenFilter"]]
        key "filterToken": str
        key "maxShingleSize": int
        key "minShingleSize": int
        key "name": Required[str]
        key "outputUnigrams": bool
        key "outputUnigramsIfNoShingles": bool
        key "tokenSeparator": str
        ``@odata.type``: Literal[#ShingleTokenFilter]
        filterToken: str
        maxShingleSize: int
        minShingleSize: int
        name: str
        outputUnigrams: bool
        outputUnigramsIfNoShingles: bool
        tokenSeparator: str


    class azure.search.documents.indexes.types.SkillNames(TypedDict, total=False):
        skillNames: list[str]


    class azure.search.documents.indexes.types.SnowballTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#SnowballTokenFilter"]]
        key "language": Required[Union[str, SnowballTokenFilterLanguage]]
        key "name": Required[str]
        ``@odata.type``: Literal[#SnowballTokenFilter]
        language: Union[str, SnowballTokenFilterLanguage]
        name: str


    class azure.search.documents.indexes.types.SoftDeleteColumnDeletionDetectionPolicy(TypedDict):
        key "@odata.type": Required[Literal["#SoftDeleteColumnDeletionDetectionPolicy"]]
        key "softDeleteColumnName": str
        key "softDeleteMarkerValue": str
        ``@odata.type``: Literal[#SoftDeleteColumnDeletionDetectionPolicy]
        softDeleteColumnName: str
        softDeleteMarkerValue: str


    class azure.search.documents.indexes.types.SplitSkill(TypedDict):
        key "@odata.type": Required[Literal["#SplitSkill"]]
        key "azureOpenAITokenizerParameters": Optional[AzureOpenAITokenizerParameters]
        key "context": str
        key "defaultLanguageCode": Union[str, SplitSkillLanguage]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "maximumPageLength": Optional[int]
        key "maximumPagesToTake": Optional[int]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        key "pageOverlapLength": Optional[int]
        key "textSplitMode": Union[str, TextSplitMode]
        key "unit": Optional[Union[str, SplitSkillUnit]]
        ``@odata.type``: Literal[#SplitSkill]
        azureOpenAITokenizerParameters: AzureOpenAITokenizerParameters
        context: str
        defaultLanguageCode: Union[str, SplitSkillLanguage]
        description: str
        inputs: list[InputFieldMappingEntry]
        maximumPageLength: int
        maximumPagesToTake: int
        name: str
        outputs: list[OutputFieldMappingEntry]
        pageOverlapLength: int
        textSplitMode: Union[str, TextSplitMode]
        unit: Union[str, SplitSkillUnit]


    class azure.search.documents.indexes.types.SqlIntegratedChangeTrackingPolicy(TypedDict):
        key "@odata.type": Required[Literal["#SqlIntegratedChangeTrackingPolicy"]]
        ``@odata.type``: Literal[#SqlIntegratedChangeTrackingPolicy]


    class azure.search.documents.indexes.types.StemmerOverrideTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#StemmerOverrideTokenFilter"]]
        key "name": Required[str]
        key "rules": Required[list[str]]
        ``@odata.type``: Literal[#StemmerOverrideTokenFilter]
        name: str
        rules: list[str]


    class azure.search.documents.indexes.types.StemmerTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#StemmerTokenFilter"]]
        key "language": Required[Union[str, StemmerTokenFilterLanguage]]
        key "name": Required[str]
        ``@odata.type``: Literal[#StemmerTokenFilter]
        language: Union[str, StemmerTokenFilterLanguage]
        name: str


    class azure.search.documents.indexes.types.StopAnalyzer(TypedDict):
        key "@odata.type": Required[Literal["#StopAnalyzer"]]
        key "name": Required[str]
        ``@odata.type``: Literal[#StopAnalyzer]
        name: str
        stopwords: list[str]


    class azure.search.documents.indexes.types.StopwordsTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#StopwordsTokenFilter"]]
        key "ignoreCase": bool
        key "name": Required[str]
        key "removeTrailing": bool
        key "stopwordsList": Union[str, StopwordsList]
        ``@odata.type``: Literal[#StopwordsTokenFilter]
        ignoreCase: bool
        name: str
        removeTrailing: bool
        stopwords: list[str]
        stopwordsList: Union[str, StopwordsList]


    class azure.search.documents.indexes.types.SynonymMap(TypedDict):
        key "@odata.etag": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "format": Required[Literal["solr"]]
        key "name": Required[str]
        key "synonyms": Required[list[str]]
        ``@odata.etag``: str
        encryptionKey: SearchResourceEncryptionKey
        format: Literal[solr]
        name: str
        synonyms: list[str]


    class azure.search.documents.indexes.types.SynonymTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#SynonymTokenFilter"]]
        key "expand": bool
        key "ignoreCase": bool
        key "name": Required[str]
        key "synonyms": Required[list[str]]
        ``@odata.type``: Literal[#SynonymTokenFilter]
        expand: bool
        ignoreCase: bool
        name: str
        synonyms: list[str]


    class azure.search.documents.indexes.types.TagScoringFunction(TypedDict, total=False):
        key "boost": Required[float]
        key "fieldName": Required[str]
        key "interpolation": Union[str, ScoringFunctionInterpolation]
        key "tag": Required[TagScoringParameters]
        key "type": Required[Literal["tag"]]
        boost: float
        fieldName: str
        interpolation: Union[str, ScoringFunctionInterpolation]
        tag: TagScoringParameters
        type: Literal[tag]


    class azure.search.documents.indexes.types.TagScoringParameters(TypedDict, total=False):
        key "tagsParameter": Required[str]
        tagsParameter: str


    class azure.search.documents.indexes.types.TextTranslationSkill(TypedDict):
        key "@odata.type": Required[Literal["#TranslationSkill"]]
        key "context": str
        key "defaultFromLanguageCode": Union[str, TextTranslationSkillLanguage]
        key "defaultToLanguageCode": Required[Union[str, TextTranslationSkillLanguage]]
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        key "suggestedFrom": Optional[Union[str, TextTranslationSkillLanguage]]
        ``@odata.type``: Literal[#TranslationSkill]
        context: str
        defaultFromLanguageCode: Union[str, TextTranslationSkillLanguage]
        defaultToLanguageCode: Union[str, TextTranslationSkillLanguage]
        description: str
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]
        suggestedFrom: Union[str, TextTranslationSkillLanguage]


    class azure.search.documents.indexes.types.TextWeights(TypedDict, total=False):
        key "weights": Required[dict[str, float]]
        weights: dict[str, float]


    class azure.search.documents.indexes.types.TruncateTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#TruncateTokenFilter"]]
        key "length": int
        key "name": Required[str]
        ``@odata.type``: Literal[#TruncateTokenFilter]
        length: int
        name: str


    class azure.search.documents.indexes.types.UaxUrlEmailTokenizer(TypedDict):
        key "@odata.type": Required[Literal["#UaxUrlEmailTokenizer"]]
        key "maxTokenLength": int
        key "name": Required[str]
        ``@odata.type``: Literal[#UaxUrlEmailTokenizer]
        maxTokenLength: int
        name: str


    class azure.search.documents.indexes.types.UniqueTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#UniqueTokenFilter"]]
        key "name": Required[str]
        key "onlyOnSamePosition": bool
        ``@odata.type``: Literal[#UniqueTokenFilter]
        name: str
        onlyOnSamePosition: bool


    class azure.search.documents.indexes.types.UpdateKnowledgeSourceFileRequest(TypedDict, total=False):
        key "content": Required[Union[str, bytes, IO[str], IO[bytes], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]]], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]], Optional[str]]]]
        key "metadata": Required[FileUploadMetadata]
        content: FileType
        metadata: FileUploadMetadata


    class azure.search.documents.indexes.types.UploadKnowledgeSourceFileMultipartRequest(TypedDict, total=False):
        key "content": Required[Union[str, bytes, IO[str], IO[bytes], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]]], tuple[Optional[str], Union[str, bytes, IO[str], IO[bytes]], Optional[str]]]]
        key "metadata": Required[FileUploadMetadata]
        content: FileType
        metadata: FileUploadMetadata


    class azure.search.documents.indexes.types.VectorSearch(TypedDict, total=False):
        algorithms: list[VectorSearchAlgorithmConfiguration]
        compressions: list[VectorSearchCompression]
        profiles: list[VectorSearchProfile]
        topicGraphProfiles: list[VectorSearchTopicGraphProfile]
        vectorizers: list[VectorSearchVectorizer]


    class azure.search.documents.indexes.types.VectorSearchAlgorithmKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXHAUSTIVE_KNN = "exhaustiveKnn"
        HNSW = "hnsw"


    class azure.search.documents.indexes.types.VectorSearchCompressionKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BINARY_QUANTIZATION = "binaryQuantization"
        SCALAR_QUANTIZATION = "scalarQuantization"


    class azure.search.documents.indexes.types.VectorSearchProfile(TypedDict, total=False):
        key "algorithm": Required[str]
        key "compression": str
        key "name": Required[str]
        key "vectorizer": str
        algorithm: str
        compression: str
        name: str
        vectorizer: str


    class azure.search.documents.indexes.types.VectorSearchTopicGraphProfile(TypedDict, total=False):
        key "defaultDiversityFactor": float
        key "defaultKind": Required[Union[str, VectorSearchTopicGraphKind]]
        key "defaultMinDiversityPoolSize": int
        key "indexName": Required[str]
        key "name": Required[str]
        defaultDiversityFactor: float
        defaultKind: Union[str, VectorSearchTopicGraphKind]
        defaultMinDiversityPoolSize: int
        indexName: str
        name: str


    class azure.search.documents.indexes.types.VectorSearchVectorizerKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AI_SERVICES_VISION = "aiServicesVision"
        AML = "aml"
        AZURE_OPEN_AI = "azureOpenAI"
        CUSTOM_WEB_API = "customWebApi"
        OPEN_AI_COMPATIBLE = "openAICompatible"


    class azure.search.documents.indexes.types.VisionVectorizeSkill(TypedDict):
        key "@odata.type": Required[Literal["#VectorizeSkill"]]
        key "context": str
        key "description": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "modelVersion": Required[Optional[str]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        ``@odata.type``: Literal[#VectorizeSkill]
        context: str
        description: str
        inputs: list[InputFieldMappingEntry]
        modelVersion: str
        name: str
        outputs: list[OutputFieldMappingEntry]


    class azure.search.documents.indexes.types.WebApiHttpHeaders(TypedDict, total=False):


    class azure.search.documents.indexes.types.WebApiSkill(TypedDict):
        key "@odata.type": Required[Literal["#WebApiSkill"]]
        key "authIdentity": Optional[SearchIndexerDataIdentity]
        key "authResourceId": Optional[str]
        key "batchSize": Optional[int]
        key "context": str
        key "degreeOfParallelism": Optional[int]
        key "description": str
        key "httpMethod": str
        key "inputs": Required[list[InputFieldMappingEntry]]
        key "name": str
        key "outputs": Required[list[OutputFieldMappingEntry]]
        key "timeout": str
        key "uri": Required[str]
        ``@odata.type``: Literal[#WebApiSkill]
        authIdentity: SearchIndexerDataIdentity
        authResourceId: str
        batchSize: int
        context: str
        degreeOfParallelism: int
        description: str
        httpHeaders: ForwardRef('WebApiHttpHeaders', module='types')
        httpMethod: str
        inputs: list[InputFieldMappingEntry]
        name: str
        outputs: list[OutputFieldMappingEntry]
        timeout: str
        uri: str


    class azure.search.documents.indexes.types.WebApiVectorizer(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchVectorizerKind.CUSTOM_WEB_API]]
        key "name": Required[str]
        customWebApiParameters: ForwardRef('WebApiVectorizerParameters', module='types')
        kind: Literal[VectorSearchVectorizerKind.CUSTOM_WEB_API]
        name: str


    class azure.search.documents.indexes.types.WebApiVectorizerParameters(TypedDict, total=False):
        key "authIdentity": Optional[SearchIndexerDataIdentity]
        key "authResourceId": Optional[str]
        key "httpMethod": str
        key "timeout": str
        key "uri": str
        authIdentity: SearchIndexerDataIdentity
        authResourceId: str
        httpHeaders: dict[str, str]
        httpMethod: str
        timeout: str
        uri: str


    class azure.search.documents.indexes.types.WebKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "kind": Required[Literal[KnowledgeSourceKind.WEB]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.WEB]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]
        webParameters: ForwardRef('WebKnowledgeSourceParameters', module='types')


    class azure.search.documents.indexes.types.WebKnowledgeSourceDomain(TypedDict, total=False):
        key "address": Required[str]
        key "includeSubpages": bool
        address: str
        includeSubpages: bool


    class azure.search.documents.indexes.types.WebKnowledgeSourceDomains(TypedDict, total=False):
        allowedDomains: list[WebKnowledgeSourceDomain]
        blockedDomains: list[WebKnowledgeSourceDomain]


    class azure.search.documents.indexes.types.WebKnowledgeSourceParameters(TypedDict, total=False):
        key "count": int
        key "freshness": str
        key "language": str
        key "market": str
        count: int
        domains: ForwardRef('WebKnowledgeSourceDomains', module='types')
        freshness: str
        language: str
        market: str


    class azure.search.documents.indexes.types.WordDelimiterTokenFilter(TypedDict):
        key "@odata.type": Required[Literal["#WordDelimiterTokenFilter"]]
        key "catenateAll": bool
        key "catenateNumbers": bool
        key "catenateWords": bool
        key "generateNumberParts": bool
        key "generateWordParts": bool
        key "name": Required[str]
        key "preserveOriginal": bool
        key "splitOnCaseChange": bool
        key "splitOnNumerics": bool
        key "stemEnglishPossessive": bool
        ``@odata.type``: Literal[#WordDelimiterTokenFilter]
        catenateAll: bool
        catenateNumbers: bool
        catenateWords: bool
        generateNumberParts: bool
        generateWordParts: bool
        name: str
        preserveOriginal: bool
        protectedWords: list[str]
        splitOnCaseChange: bool
        splitOnNumerics: bool
        stemEnglishPossessive: bool


    class azure.search.documents.indexes.types.WorkIQKnowledgeSource(TypedDict):
        key "@odata.etag": str
        key "description": str
        key "encryptionKey": Optional[SearchResourceEncryptionKey]
        key "kind": Required[Literal[KnowledgeSourceKind.WORK_IQ]]
        key "name": Required[str]
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        key "workIQParameters": Required[WorkIQKnowledgeSourceParameters]
        ``@odata.etag``: str
        description: str
        encryptionKey: SearchResourceEncryptionKey
        kind: Literal[KnowledgeSourceKind.WORK_IQ]
        name: str
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]
        workIQParameters: WorkIQKnowledgeSourceParameters


    class azure.search.documents.indexes.types.WorkIQKnowledgeSourceParameters(TypedDict, total=False):
        key "entraAppAuthentication": Required[EntraAppAuthentication]
        entraAppAuthentication: EntraAppAuthentication


namespace azure.search.documents.knowledgebases

    class azure.search.documents.knowledgebases.KnowledgeBaseRetrievalClient(_KnowledgeBaseRetrievalClient): implements ContextManager 

        def __init__(
                self, 
                endpoint: str, 
                credential: Union[AzureKeyCredential, TokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        def close(self) -> None: ...

        @overload
        def retrieve(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeBaseRetrievalResponse: ...

        @overload
        def retrieve(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeBaseRetrievalResponse: ...

        @overload
        def retrieve(
                self, 
                retrieval_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeBaseRetrievalResponse: ...

        @overload
        def retrieve_stream(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> Stream[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent]]: ...

        @overload
        def retrieve_stream(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> Stream[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent]]: ...

        @overload
        def retrieve_stream(
                self, 
                retrieval_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> Stream[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent]]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...


    class azure.search.documents.knowledgebases.KnowledgeBaseRetrievalEvent:
        data: Optional[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent, dict[str, Any], list[Any], str, int, float, bool]]
        event_type: str

        def __init__(
                self, 
                event_type: str, 
                data: KnowledgeBaseRetrievalEventData
            ) -> None: ...

        def __repr__(self) -> str: ...


    class azure.search.documents.knowledgebases.KnowledgeBaseRetrievalStream(Iterator[KnowledgeBaseRetrievalEvent]): implements ContextManager , Iterator 

        def __init__(
                self, 
                *, 
                raw_stream: Iterator[bytes], 
                response: Any
            ) -> None: ...

        def close(self) -> None: ...


namespace azure.search.documents.knowledgebases.aio

    class azure.search.documents.knowledgebases.aio.AsyncKnowledgeBaseRetrievalStream(AsyncIterator[KnowledgeBaseRetrievalEvent]): implements AsyncContextManager , AsyncIterable , AsyncIterator 

        def __init__(
                self, 
                *, 
                raw_stream: AsyncIterator[bytes], 
                response: Any
            ) -> None: ...

        async def close(self) -> None: ...


    class azure.search.documents.knowledgebases.aio.KnowledgeBaseRetrievalClient(_KnowledgeBaseRetrievalClient): implements AsyncContextManager 

        def __init__(
                self, 
                endpoint: str, 
                credential: Union[AzureKeyCredential, AsyncTokenCredential], 
                *, 
                api_version: Union[str, ApiVersion] = ..., 
                audience: Optional[str] = ..., 
                **kwargs: Any
            ) -> None: ...

        async def close(self) -> None: ...

        @overload
        async def retrieve(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeBaseRetrievalResponse: ...

        @overload
        async def retrieve(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeBaseRetrievalResponse: ...

        @overload
        async def retrieve(
                self, 
                retrieval_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> KnowledgeBaseRetrievalResponse: ...

        @overload
        async def retrieve_stream(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncStream[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent]]: ...

        @overload
        async def retrieve_stream(
                self, 
                retrieval_request: KnowledgeBaseRetrievalRequest, 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncStream[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent]]: ...

        @overload
        async def retrieve_stream(
                self, 
                retrieval_request: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                query_source_authorization: Optional[str] = ..., 
                query_work_iq_source_authorization: Optional[str] = ..., 
                **kwargs: Any
            ) -> AsyncStream[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent]]: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...


    class azure.search.documents.knowledgebases.aio.KnowledgeBaseRetrievalEvent:
        data: Optional[Union[KnowledgeBaseRetrievalStartedEvent, KnowledgeBaseActivityStartedEvent, KnowledgeBaseActivityRecord, KnowledgeBaseAnswerCompletedEvent, list[KnowledgeBaseReference], KnowledgeBaseStreamErrorEvent, KnowledgeBaseResponseCompletedEvent, dict[str, Any], list[Any], str, int, float, bool]]
        event_type: str

        def __init__(
                self, 
                event_type: str, 
                data: KnowledgeBaseRetrievalEventData
            ) -> None: ...

        def __repr__(self) -> str: ...


namespace azure.search.documents.knowledgebases.models

    class azure.search.documents.knowledgebases.models.AIServices(_Model):
        api_key: Optional[str]
        uri: str

        @overload
        def __init__(
                self, 
                *, 
                api_key: Optional[str] = ..., 
                uri: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.AgentRuntimeGraphHydrateDocumentsParams(_Model):
        select: Optional[str]
        top: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                select: Optional[str] = ..., 
                top: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.AgentRuntimeGraphParams(_Model):
        include_query: Optional[bool]
        provenance: Optional[AgentRuntimeGraphProvenanceParams]

        @overload
        def __init__(
                self, 
                *, 
                include_query: Optional[bool] = ..., 
                provenance: Optional[AgentRuntimeGraphProvenanceParams] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.AgentRuntimeGraphProvenanceParams(_Model):
        hydrate_documents: Optional[AgentRuntimeGraphHydrateDocumentsParams]
        kind: Optional[Union[str, KnowledgeSourceGraphProvenanceKind]]

        @overload
        def __init__(
                self, 
                *, 
                hydrate_documents: Optional[AgentRuntimeGraphHydrateDocumentsParams] = ..., 
                kind: Optional[Union[str, KnowledgeSourceGraphProvenanceKind]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.AssetStore(_Model):
        connection_string: str
        container_name: str

        @overload
        def __init__(
                self, 
                *, 
                connection_string: str, 
                container_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.AzureBlobKnowledgeSourceParams(KnowledgeSourceParams, discriminator='azureBlob'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        graph_parameters: Optional[AgentRuntimeGraphParams]
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.AZURE_BLOB]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]
        topic_graph: Optional[VectorQueryTopicGraph]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                graph_parameters: Optional[AgentRuntimeGraphParams] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.CompletedSynchronizationState(_Model):
        end_time: datetime
        graph_statistics: Optional[KnowledgeSourceGraphStatistics]
        items_skipped: int
        items_updates_failed: int
        items_updates_processed: int
        start_time: datetime

        @overload
        def __init__(
                self, 
                *, 
                end_time: datetime, 
                items_skipped: int, 
                items_updates_failed: int, 
                items_updates_processed: int, 
                start_time: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.FabricDataAgentKnowledgeSourceParams(KnowledgeSourceParams, discriminator='fabricDataAgent'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.FABRIC_DATA_AGENT]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.FabricOntologyKnowledgeSourceParams(KnowledgeSourceParams, discriminator='fabricOntology'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.FABRIC_ONTOLOGY]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.FileKnowledgeSourceParams(KnowledgeSourceParams, discriminator='file'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.FILE]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.FreshnessPolicy(_Model):
        boosting_duration: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                boosting_duration: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.ImageServingStatistics(_Model):
        images_retrieved: Optional[int]
        images_sent_to_model: Optional[int]
        served_images: Optional[list[ServedImage]]
        total_image_size_bytes: Optional[int]
        verbalization_used: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                images_retrieved: Optional[int] = ..., 
                images_sent_to_model: Optional[int] = ..., 
                served_images: Optional[list[ServedImage]] = ..., 
                total_image_size_bytes: Optional[int] = ..., 
                verbalization_used: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.IndexedOneLakeKnowledgeSourceParams(KnowledgeSourceParams, discriminator='indexedOneLake'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.INDEXED_ONELAKE]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.IndexedSharePointKnowledgeSourceParams(KnowledgeSourceParams, discriminator='indexedSharePoint'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.INDEXED_SHARE_POINT]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.IndexedSqlKnowledgeSourceParams(KnowledgeSourceParams, discriminator='indexedSql'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.INDEXED_SQL]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseActivityCompletedStreamEvent(KnowledgeBaseRetrievalStreamEvent):
        value: KnowledgeBaseActivityRecord

        @overload
        def __init__(
                self, 
                *, 
                value: KnowledgeBaseActivityRecord
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseActivityRecord(_Model):
        completed_at: Optional[datetime]
        elapsed_ms: Optional[int]
        error: Optional[KnowledgeBaseErrorDetail]
        id: int
        started_at: Optional[datetime]
        type: str
        warning: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                started_at: Optional[datetime] = ..., 
                type: str, 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseActivityRecordModel(_Model):
        deployment_id: Optional[str]
        model_name: str

        @overload
        def __init__(
                self, 
                *, 
                deployment_id: Optional[str] = ..., 
                model_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseActivityRecordType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENTIC_REASONING = "agenticReasoning"
        AZURE_BLOB = "azureBlob"
        FABRIC_DATA_AGENT = "fabricDataAgent"
        FABRIC_ONTOLOGY = "fabricOntology"
        FILE = "file"
        GRAPH_SEARCH = "graphSearch"
        INDEXED_ONELAKE = "indexedOneLake"
        INDEXED_SHARE_POINT = "indexedSharePoint"
        INDEXED_SQL = "indexedSql"
        MCP_SERVER = "mcpServer"
        MODEL_ANSWER_SYNTHESIS = "modelAnswerSynthesis"
        MODEL_QUERY_PLANNING = "modelQueryPlanning"
        MODEL_WEB_SUMMARIZATION = "modelWebSummarization"
        REMOTE_SHARE_POINT = "remoteSharePoint"
        SEARCH_INDEX = "searchIndex"
        WEB = "web"
        WORK_IQ = "workIQ"


    class azure.search.documents.knowledgebases.models.KnowledgeBaseActivityStartedEvent(_Model):
        id: int
        knowledge_source_name: Optional[str]
        started_at: datetime
        type: Union[str, KnowledgeBaseActivityRecordType]

        @overload
        def __init__(
                self, 
                *, 
                id: int, 
                knowledge_source_name: Optional[str] = ..., 
                started_at: datetime, 
                type: Union[str, KnowledgeBaseActivityRecordType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseActivityStartedStreamEvent(KnowledgeBaseRetrievalStreamEvent):
        value: KnowledgeBaseActivityStartedEvent

        @overload
        def __init__(
                self, 
                *, 
                value: KnowledgeBaseActivityStartedEvent
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseAgenticReasoningActivityRecord(KnowledgeBaseActivityRecord, discriminator='agenticReasoning'):
        completed_at: datetime
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        logical_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort]
        reasoning_tokens: Optional[int]
        retrieval_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.AGENTIC_REASONING]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                logical_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort] = ..., 
                reasoning_tokens: Optional[int] = ..., 
                retrieval_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseAnswerCompletedEvent(_Model):
        message: KnowledgeBaseMessage
        message_index: int

        @overload
        def __init__(
                self, 
                *, 
                message: KnowledgeBaseMessage, 
                message_index: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseAnswerCompletedStreamEvent(KnowledgeBaseRetrievalStreamEvent):
        value: KnowledgeBaseAnswerCompletedEvent

        @overload
        def __init__(
                self, 
                *, 
                value: KnowledgeBaseAnswerCompletedEvent
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseAzureBlobActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseAzureBlobActivityRecord(KnowledgeBaseActivityRecord, discriminator='azureBlob'):
        azure_blob_arguments: Optional[KnowledgeBaseAzureBlobActivityArguments]
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.AZURE_BLOB]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                azure_blob_arguments: Optional[KnowledgeBaseAzureBlobActivityArguments] = ..., 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseAzureBlobReference(KnowledgeBaseReference, discriminator='azureBlob'):
        activity_source: int
        blob_url: Optional[str]
        citation_url: Optional[str]
        id: str
        reranker_score: float
        search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo]
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.AZURE_BLOB]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                blob_url: Optional[str] = ..., 
                citation_url: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseErrorAdditionalInfo(_Model):
        info: Optional[dict[str, Any]]
        type: Optional[str]


    class azure.search.documents.knowledgebases.models.KnowledgeBaseErrorDetail(_Model):
        additional_info: Optional[list[KnowledgeBaseErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[KnowledgeBaseErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.search.documents.knowledgebases.models.KnowledgeBaseErrorStreamEvent(KnowledgeBaseRetrievalStreamEvent):
        value: KnowledgeBaseStreamErrorEvent

        @overload
        def __init__(
                self, 
                *, 
                value: KnowledgeBaseStreamErrorEvent
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFabricDataAgentActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFabricDataAgentActivityRecord(KnowledgeBaseActivityRecord, discriminator='fabricDataAgent'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        fabric_data_agent_arguments: Optional[KnowledgeBaseFabricDataAgentActivityArguments]
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.FABRIC_DATA_AGENT]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                fabric_data_agent_arguments: Optional[KnowledgeBaseFabricDataAgentActivityArguments] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFabricDataAgentReference(KnowledgeBaseReference, discriminator='fabricDataAgent'):
        activity_source: int
        data_agent_id: Optional[str]
        id: str
        reranker_score: float
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.FABRIC_DATA_AGENT]
        workspace_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                data_agent_id: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ..., 
                workspace_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFabricOntologyActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFabricOntologyActivityRecord(KnowledgeBaseActivityRecord, discriminator='fabricOntology'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        fabric_ontology_arguments: Optional[KnowledgeBaseFabricOntologyActivityArguments]
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.FABRIC_ONTOLOGY]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                fabric_ontology_arguments: Optional[KnowledgeBaseFabricOntologyActivityArguments] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFabricOntologyReference(KnowledgeBaseReference, discriminator='fabricOntology'):
        activity_source: int
        id: str
        ontology_id: Optional[str]
        reranker_score: float
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.FABRIC_ONTOLOGY]
        workspace_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                id: str, 
                ontology_id: Optional[str] = ..., 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ..., 
                workspace_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFileActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFileActivityRecord(KnowledgeBaseActivityRecord, discriminator='file'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        file_arguments: Optional[KnowledgeBaseFileActivityArguments]
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.FILE]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                file_arguments: Optional[KnowledgeBaseFileActivityArguments] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseFileReference(KnowledgeBaseReference, discriminator='file'):
        activity_source: int
        citation_url: Optional[str]
        doc_name: Optional[str]
        id: str
        reranker_score: float
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.FILE]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                citation_url: Optional[str] = ..., 
                doc_name: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseGraphSearchActivityArguments(_Model):
        attempts: Optional[int]
        gql: Optional[str]
        graph_index_name: Optional[str]
        input_tokens: Optional[int]
        model_elapsed_ms: Optional[int]
        model_name: Optional[str]
        natural_language_query: Optional[str]
        outcome: Optional[str]
        output_tokens: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                attempts: Optional[int] = ..., 
                gql: Optional[str] = ..., 
                graph_index_name: Optional[str] = ..., 
                input_tokens: Optional[int] = ..., 
                model_elapsed_ms: Optional[int] = ..., 
                model_name: Optional[str] = ..., 
                natural_language_query: Optional[str] = ..., 
                outcome: Optional[str] = ..., 
                output_tokens: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseGraphSearchActivityRecord(KnowledgeBaseActivityRecord, discriminator='graphSearch'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        graph_search_arguments: Optional[KnowledgeBaseGraphSearchActivityArguments]
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.GRAPH_SEARCH]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                graph_search_arguments: Optional[KnowledgeBaseGraphSearchActivityArguments] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseGraphSearchReference(KnowledgeBaseReference, discriminator='graphSearch'):
        activity_source: int
        graph_index_name: Optional[str]
        id: str
        reranker_score: float
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.GRAPH_SEARCH]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                graph_index_name: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseImageContent(_Model):
        url: str

        @overload
        def __init__(
                self, 
                *, 
                url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedOneLakeActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedOneLakeActivityRecord(KnowledgeBaseActivityRecord, discriminator='indexedOneLake'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        indexed_one_lake_arguments: Optional[KnowledgeBaseIndexedOneLakeActivityArguments]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.INDEXED_ONELAKE]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                indexed_one_lake_arguments: Optional[KnowledgeBaseIndexedOneLakeActivityArguments] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedOneLakeReference(KnowledgeBaseReference, discriminator='indexedOneLake'):
        activity_source: int
        citation_url: Optional[str]
        doc_url: Optional[str]
        id: str
        reranker_score: float
        search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo]
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.INDEXED_ONELAKE]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                citation_url: Optional[str] = ..., 
                doc_url: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedSharePointActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedSharePointActivityRecord(KnowledgeBaseActivityRecord, discriminator='indexedSharePoint'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        indexed_share_point_arguments: Optional[KnowledgeBaseIndexedSharePointActivityArguments]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.INDEXED_SHARE_POINT]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                indexed_share_point_arguments: Optional[KnowledgeBaseIndexedSharePointActivityArguments] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedSharePointReference(KnowledgeBaseReference, discriminator='indexedSharePoint'):
        activity_source: int
        citation_url: Optional[str]
        doc_url: Optional[str]
        id: str
        reranker_score: float
        search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo]
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.INDEXED_SHARE_POINT]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                citation_url: Optional[str] = ..., 
                doc_url: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedSqlActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedSqlActivityRecord(KnowledgeBaseActivityRecord, discriminator='indexedSql'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        indexed_sql_arguments: Optional[KnowledgeBaseIndexedSqlActivityArguments]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.INDEXED_SQL]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                indexed_sql_arguments: Optional[KnowledgeBaseIndexedSqlActivityArguments] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseIndexedSqlReference(KnowledgeBaseReference, discriminator='indexedSql'):
        activity_source: int
        citation_url: Optional[str]
        doc_url: Optional[str]
        id: str
        reranker_score: float
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.INDEXED_SQL]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                citation_url: Optional[str] = ..., 
                doc_url: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMcpServerActivityArguments(_Model):
        tool_arguments: Optional[dict[str, Any]]
        tool_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                tool_arguments: Optional[dict[str, Any]] = ..., 
                tool_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMcpServerActivityRecord(KnowledgeBaseActivityRecord, discriminator='mcpServer'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        mcp_server_arguments: Optional[KnowledgeBaseMcpServerActivityArguments]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.MCP_SERVER]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                mcp_server_arguments: Optional[KnowledgeBaseMcpServerActivityArguments] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMcpServerReference(KnowledgeBaseReference, discriminator='mcpServer'):
        activity_source: int
        id: str
        reranker_score: float
        source_data: dict[str, any]
        title: Optional[str]
        tool_name: Optional[str]
        type: Literal[KnowledgeBaseReferenceType.MCP_SERVER]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                id: str, 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ..., 
                title: Optional[str] = ..., 
                tool_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMessage(_Model):
        content: list[KnowledgeBaseMessageContent]
        role: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                content: list[KnowledgeBaseMessageContent], 
                role: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMessageContent(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMessageContentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMAGE = "image"
        TEXT = "text"


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMessageImageContent(KnowledgeBaseMessageContent, discriminator='image'):
        image: KnowledgeBaseImageContent
        type: Literal[KnowledgeBaseMessageContentType.IMAGE]

        @overload
        def __init__(
                self, 
                *, 
                image: KnowledgeBaseImageContent
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseMessageTextContent(KnowledgeBaseMessageContent, discriminator='text'):
        text: str
        type: Literal[KnowledgeBaseMessageContentType.TEXT]

        @overload
        def __init__(
                self, 
                *, 
                text: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseModelAnswerSynthesisActivityRecord(KnowledgeBaseActivityRecord, discriminator='modelAnswerSynthesis'):
        completed_at: datetime
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        input_tokens: Optional[int]
        model: Optional[KnowledgeBaseActivityRecordModel]
        output_tokens: Optional[int]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.MODEL_ANSWER_SYNTHESIS]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                input_tokens: Optional[int] = ..., 
                model: Optional[KnowledgeBaseActivityRecordModel] = ..., 
                output_tokens: Optional[int] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseModelQueryPlanningActivityRecord(KnowledgeBaseActivityRecord, discriminator='modelQueryPlanning'):
        completed_at: datetime
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        input_tokens: Optional[int]
        model: Optional[KnowledgeBaseActivityRecordModel]
        output_tokens: Optional[int]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.MODEL_QUERY_PLANNING]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                input_tokens: Optional[int] = ..., 
                model: Optional[KnowledgeBaseActivityRecordModel] = ..., 
                output_tokens: Optional[int] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseModelWebSummarizationActivityRecord(KnowledgeBaseActivityRecord, discriminator='modelWebSummarization'):
        completed_at: datetime
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        input_tokens_count: Optional[int]
        model: Optional[KnowledgeBaseActivityRecordModel]
        output_tokens_count: Optional[int]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.MODEL_WEB_SUMMARIZATION]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                input_tokens_count: Optional[int] = ..., 
                model: Optional[KnowledgeBaseActivityRecordModel] = ..., 
                output_tokens_count: Optional[int] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseQueryHintProcessing(_Model):
        generated_boost: Optional[str]
        generated_filter: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                generated_boost: Optional[str] = ..., 
                generated_filter: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseReference(_Model):
        activity_source: int
        id: str
        reranker_score: Optional[float]
        source_data: Optional[dict[str, Any]]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                id: str, 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ..., 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseReferenceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_BLOB = "azureBlob"
        FABRIC_DATA_AGENT = "fabricDataAgent"
        FABRIC_ONTOLOGY = "fabricOntology"
        FILE = "file"
        GRAPH_SEARCH = "graphSearch"
        INDEXED_ONELAKE = "indexedOneLake"
        INDEXED_SHARE_POINT = "indexedSharePoint"
        INDEXED_SQL = "indexedSql"
        MCP_SERVER = "mcpServer"
        REMOTE_SHARE_POINT = "remoteSharePoint"
        SEARCH_INDEX = "searchIndex"
        WEB = "web"
        WORK_IQ = "workIQ"


    class azure.search.documents.knowledgebases.models.KnowledgeBaseReferencesCompletedStreamEvent(KnowledgeBaseRetrievalStreamEvent):
        value: list[KnowledgeBaseReference]

        @overload
        def __init__(
                self, 
                *, 
                value: list[KnowledgeBaseReference]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRemoteSharePointActivityArguments(_Model):
        filter_expression_add_on: Optional[str]
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                filter_expression_add_on: Optional[str] = ..., 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRemoteSharePointActivityRecord(KnowledgeBaseActivityRecord, discriminator='remoteSharePoint'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        remote_share_point_arguments: Optional[KnowledgeBaseRemoteSharePointActivityArguments]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.REMOTE_SHARE_POINT]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                remote_share_point_arguments: Optional[KnowledgeBaseRemoteSharePointActivityArguments] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRemoteSharePointReference(KnowledgeBaseReference, discriminator='remoteSharePoint'):
        activity_source: int
        id: str
        reranker_score: float
        search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo]
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.REMOTE_SHARE_POINT]
        web_url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                id: str, 
                reranker_score: Optional[float] = ..., 
                search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo] = ..., 
                source_data: Optional[dict[str, Any]] = ..., 
                web_url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseResponseCompletedEvent(_Model):
        response: KnowledgeBaseRetrievalResponse
        status_code: Union[int, KnowledgeBaseRetrievalStatusCode]

        @overload
        def __init__(
                self, 
                *, 
                response: KnowledgeBaseRetrievalResponse, 
                status_code: Union[int, KnowledgeBaseRetrievalStatusCode]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseResponseCompletedStreamEvent(KnowledgeBaseRetrievalStreamEvent):
        value: KnowledgeBaseResponseCompletedEvent

        @overload
        def __init__(
                self, 
                *, 
                value: KnowledgeBaseResponseCompletedEvent
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRetrievalRequest(_Model):
        include_activity: Optional[bool]
        intents: Optional[list[KnowledgeRetrievalIntent]]
        knowledge_source_params: Optional[list[KnowledgeSourceParams]]
        max_output_documents: Optional[int]
        max_output_size: Optional[int]
        max_output_size_in_tokens: Optional[int]
        max_runtime_in_seconds: Optional[int]
        messages: Optional[list[KnowledgeBaseMessage]]
        output_mode: Optional[Union[str, KnowledgeRetrievalOutputMode]]
        retrieval_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort]
        tool_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                include_activity: Optional[bool] = ..., 
                intents: Optional[list[KnowledgeRetrievalIntent]] = ..., 
                knowledge_source_params: Optional[list[KnowledgeSourceParams]] = ..., 
                max_output_documents: Optional[int] = ..., 
                max_output_size: Optional[int] = ..., 
                max_output_size_in_tokens: Optional[int] = ..., 
                max_runtime_in_seconds: Optional[int] = ..., 
                messages: Optional[list[KnowledgeBaseMessage]] = ..., 
                output_mode: Optional[Union[str, KnowledgeRetrievalOutputMode]] = ..., 
                retrieval_reasoning_effort: Optional[KnowledgeRetrievalReasoningEffort] = ..., 
                tool_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRetrievalResponse(_Model):
        activity: Optional[list[KnowledgeBaseActivityRecord]]
        references: Optional[list[KnowledgeBaseReference]]
        response: Optional[list[KnowledgeBaseMessage]]
        response_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo]

        @overload
        def __init__(
                self, 
                *, 
                activity: Optional[list[KnowledgeBaseActivityRecord]] = ..., 
                references: Optional[list[KnowledgeBaseReference]] = ..., 
                response: Optional[list[KnowledgeBaseMessage]] = ..., 
                response_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRetrievalStartedEvent(_Model):
        knowledge_base_name: str
        output_mode: Union[str, KnowledgeRetrievalOutputMode]
        reasoning_effort: KnowledgeRetrievalReasoningEffort
        request_id: str

        @overload
        def __init__(
                self, 
                *, 
                knowledge_base_name: str, 
                output_mode: Union[str, KnowledgeRetrievalOutputMode], 
                reasoning_effort: KnowledgeRetrievalReasoningEffort, 
                request_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRetrievalStartedStreamEvent(KnowledgeBaseRetrievalStreamEvent):
        value: KnowledgeBaseRetrievalStartedEvent

        @overload
        def __init__(
                self, 
                *, 
                value: KnowledgeBaseRetrievalStartedEvent
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRetrievalStatusCode(int, Enum, metaclass=CaseInsensitiveEnumMeta):
        OK = 200
        PARTIAL_CONTENT = 206


    class azure.search.documents.knowledgebases.models.KnowledgeBaseRetrievalStreamEvent(_Model):


    class azure.search.documents.knowledgebases.models.KnowledgeBaseSearchIndexActivityArguments(_Model):
        filter: Optional[str]
        query_type: Optional[Union[str, QueryType]]
        search: Optional[str]
        search_fields: Optional[list[SearchIndexFieldReference]]
        semantic_configuration_name: Optional[str]
        source_data_fields: Optional[list[SearchIndexFieldReference]]

        @overload
        def __init__(
                self, 
                *, 
                filter: Optional[str] = ..., 
                query_type: Optional[Union[str, QueryType]] = ..., 
                search: Optional[str] = ..., 
                search_fields: Optional[list[SearchIndexFieldReference]] = ..., 
                semantic_configuration_name: Optional[str] = ..., 
                source_data_fields: Optional[list[SearchIndexFieldReference]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseSearchIndexActivityRecord(KnowledgeBaseActivityRecord, discriminator='searchIndex'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_hint_processing: Optional[KnowledgeBaseQueryHintProcessing]
        query_time: Optional[datetime]
        search_index_arguments: Optional[KnowledgeBaseSearchIndexActivityArguments]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.SEARCH_INDEX]
        warning: str

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_hint_processing: Optional[KnowledgeBaseQueryHintProcessing] = ..., 
                query_time: Optional[datetime] = ..., 
                search_index_arguments: Optional[KnowledgeBaseSearchIndexActivityArguments] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseSearchIndexReference(KnowledgeBaseReference, discriminator='searchIndex'):
        activity_source: int
        citation_url: Optional[str]
        doc_key: Optional[str]
        id: str
        reranker_score: float
        search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo]
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.SEARCH_INDEX]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                citation_url: Optional[str] = ..., 
                doc_key: Optional[str] = ..., 
                id: str, 
                reranker_score: Optional[float] = ..., 
                search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseStreamErrorEvent(_Model):
        activity: Optional[list[KnowledgeBaseActivityRecord]]
        error: KnowledgeBaseErrorDetail

        @overload
        def __init__(
                self, 
                *, 
                activity: Optional[list[KnowledgeBaseActivityRecord]] = ..., 
                error: KnowledgeBaseErrorDetail
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseWebActivityArguments(_Model):
        count: Optional[int]
        freshness: Optional[str]
        language: Optional[str]
        market: Optional[str]
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                freshness: Optional[str] = ..., 
                language: Optional[str] = ..., 
                market: Optional[str] = ..., 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseWebActivityRecord(KnowledgeBaseActivityRecord, discriminator='web'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.WEB]
        warning: str
        web_arguments: Optional[KnowledgeBaseWebActivityArguments]

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ..., 
                web_arguments: Optional[KnowledgeBaseWebActivityArguments] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseWebReference(KnowledgeBaseReference, discriminator='web'):
        activity_source: int
        id: str
        reranker_score: float
        source_data: dict[str, any]
        title: Optional[str]
        type: Literal[KnowledgeBaseReferenceType.WEB]
        url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                id: str, 
                reranker_score: Optional[float] = ..., 
                source_data: Optional[dict[str, Any]] = ..., 
                title: Optional[str] = ..., 
                url: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseWorkIQActivityArguments(_Model):
        search: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                search: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseWorkIQActivityRecord(KnowledgeBaseActivityRecord, discriminator='workIQ'):
        completed_at: datetime
        count: Optional[int]
        elapsed_ms: int
        error: KnowledgeBaseErrorDetail
        id: int
        image_serving: Optional[ImageServingStatistics]
        knowledge_source_name: Optional[str]
        query_time: Optional[datetime]
        started_at: datetime
        type: Literal[KnowledgeBaseActivityRecordType.WORK_IQ]
        warning: str
        work_iq_arguments: Optional[KnowledgeBaseWorkIQActivityArguments]

        @overload
        def __init__(
                self, 
                *, 
                completed_at: Optional[datetime] = ..., 
                count: Optional[int] = ..., 
                elapsed_ms: Optional[int] = ..., 
                error: Optional[KnowledgeBaseErrorDetail] = ..., 
                id: int, 
                image_serving: Optional[ImageServingStatistics] = ..., 
                knowledge_source_name: Optional[str] = ..., 
                query_time: Optional[datetime] = ..., 
                started_at: Optional[datetime] = ..., 
                warning: Optional[str] = ..., 
                work_iq_arguments: Optional[KnowledgeBaseWorkIQActivityArguments] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeBaseWorkIQReference(KnowledgeBaseReference, discriminator='workIQ'):
        activity_source: int
        id: str
        reranker_score: float
        search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo]
        source_data: dict[str, any]
        type: Literal[KnowledgeBaseReferenceType.WORK_IQ]

        @overload
        def __init__(
                self, 
                *, 
                activity_source: int, 
                id: str, 
                reranker_score: Optional[float] = ..., 
                search_sensitivity_label_info: Optional[PurviewSensitivityLabelInfo] = ..., 
                source_data: Optional[dict[str, Any]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalAutoReasoningEffort(KnowledgeRetrievalReasoningEffort, discriminator='auto'):
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.AUTO]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalIntent(_Model):
        type: str

        @overload
        def __init__(
                self, 
                *, 
                type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalIntentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SEMANTIC = "semantic"


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalLowReasoningEffort(KnowledgeRetrievalReasoningEffort, discriminator='low'):
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.LOW]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalMediumReasoningEffort(KnowledgeRetrievalReasoningEffort, discriminator='medium'):
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.MEDIUM]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalMinimalReasoningEffort(KnowledgeRetrievalReasoningEffort, discriminator='minimal'):
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.MINIMAL]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalOutputMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANSWER_SYNTHESIS = "answerSynthesis"
        EXTRACTIVE_DATA = "extractiveData"


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalReasoningEffort(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalReasoningEffortKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        LOW = "low"
        MEDIUM = "medium"
        MINIMAL = "minimal"


    class azure.search.documents.knowledgebases.models.KnowledgeRetrievalSemanticIntent(KnowledgeRetrievalIntent, discriminator='semantic'):
        search: str
        type: Literal[KnowledgeRetrievalIntentType.SEMANTIC]

        @overload
        def __init__(
                self, 
                *, 
                search: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceAzureOpenAIVectorizer(KnowledgeSourceVectorizer, discriminator='azureOpenAI'):
        azure_open_ai_parameters: Optional[AzureOpenAIVectorizerParameters]
        kind: Literal[VectorSearchVectorizerKind.AZURE_OPEN_AI]

        @overload
        def __init__(
                self, 
                *, 
                azure_open_ai_parameters: Optional[AzureOpenAIVectorizerParameters] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceCache(_Model):
        enable_reprocessing: Optional[bool]
        identity: Optional[SearchIndexerDataIdentity]
        storage_connection_string: str

        @overload
        def __init__(
                self, 
                *, 
                enable_reprocessing: Optional[bool] = ..., 
                identity: Optional[SearchIndexerDataIdentity] = ..., 
                storage_connection_string: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceGraphProvenanceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HYDRATE = "hydrate"
        NONE = "none"


    class azure.search.documents.knowledgebases.models.KnowledgeSourceGraphStatistics(_Model):
        ontology_name: Optional[str]
        triples_written: int


    class azure.search.documents.knowledgebases.models.KnowledgeSourceIngestionParameters(_Model):
        ai_services: Optional[AIServices]
        asset_store: Optional[AssetStore]
        cache: Optional[KnowledgeSourceCache]
        chat_completion_model: Optional[KnowledgeBaseModel]
        content_extraction_mode: Optional[Union[str, KnowledgeSourceContentExtractionMode]]
        disable_image_verbalization: Optional[bool]
        embedding_model: Optional[KnowledgeSourceVectorizer]
        freshness_policy: Optional[FreshnessPolicy]
        identity: Optional[SearchIndexerDataIdentity]
        ingestion_permission_options: Optional[list[Union[str, KnowledgeSourceIngestionPermissionOption]]]
        ingestion_schedule: Optional[IndexingSchedule]
        network_access_mode: Optional[Union[str, KnowledgeSourceNetworkAccessMode]]

        @overload
        def __init__(
                self, 
                *, 
                ai_services: Optional[AIServices] = ..., 
                asset_store: Optional[AssetStore] = ..., 
                cache: Optional[KnowledgeSourceCache] = ..., 
                chat_completion_model: Optional[KnowledgeBaseModel] = ..., 
                content_extraction_mode: Optional[Union[str, KnowledgeSourceContentExtractionMode]] = ..., 
                disable_image_verbalization: Optional[bool] = ..., 
                embedding_model: Optional[KnowledgeSourceVectorizer] = ..., 
                freshness_policy: Optional[FreshnessPolicy] = ..., 
                identity: Optional[SearchIndexerDataIdentity] = ..., 
                ingestion_permission_options: Optional[list[Union[str, KnowledgeSourceIngestionPermissionOption]]] = ..., 
                ingestion_schedule: Optional[IndexingSchedule] = ..., 
                network_access_mode: Optional[Union[str, KnowledgeSourceNetworkAccessMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceNetworkAccessMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PRIVATE = "private"
        PUBLIC = "public"


    class azure.search.documents.knowledgebases.models.KnowledgeSourceOpenAICompatibleVectorizer(KnowledgeSourceVectorizer, discriminator='openAICompatible'):
        kind: Literal[VectorSearchVectorizerKind.OPEN_AI_COMPATIBLE]
        open_ai_compatible_parameters: OpenAICompatibleVectorizerParameters

        @overload
        def __init__(
                self, 
                *, 
                open_ai_compatible_parameters: OpenAICompatibleVectorizerParameters
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceParams(_Model):
        always_query_source: Optional[bool]
        enable_image_serving: Optional[bool]
        fail_on_error: Optional[bool]
        include_reference_source_data: Optional[bool]
        include_references: Optional[bool]
        kind: str
        knowledge_source_name: str
        max_output_documents: Optional[int]
        never_query_source: Optional[bool]
        reranker_threshold: Optional[float]
        results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                kind: str, 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceStatistics(_Model):
        average_items_processed_per_synchronization: int
        average_synchronization_duration: str
        total_synchronization: int

        @overload
        def __init__(
                self, 
                *, 
                average_items_processed_per_synchronization: int, 
                average_synchronization_duration: str, 
                total_synchronization: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceStatus(_Model):
        current_synchronization_state: Optional[SynchronizationState]
        file_capacity: Optional[KnowledgeSourceFileCapacity]
        kind: Optional[Union[str, KnowledgeSourceKind]]
        last_synchronization_state: Optional[CompletedSynchronizationState]
        statistics: Optional[KnowledgeSourceStatistics]
        synchronization_interval: Optional[str]
        synchronization_status: Union[str, KnowledgeSourceSynchronizationStatus]

        @overload
        def __init__(
                self, 
                *, 
                current_synchronization_state: Optional[SynchronizationState] = ..., 
                kind: Optional[Union[str, KnowledgeSourceKind]] = ..., 
                last_synchronization_state: Optional[CompletedSynchronizationState] = ..., 
                statistics: Optional[KnowledgeSourceStatistics] = ..., 
                synchronization_interval: Optional[str] = ..., 
                synchronization_status: Union[str, KnowledgeSourceSynchronizationStatus]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceSynchronizationError(_Model):
        details: Optional[str]
        doc_id: Optional[str]
        documentation_link: Optional[str]
        error_message: str
        name: Optional[str]
        status_code: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                details: Optional[str] = ..., 
                doc_id: Optional[str] = ..., 
                documentation_link: Optional[str] = ..., 
                error_message: str, 
                name: Optional[str] = ..., 
                status_code: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.KnowledgeSourceVectorizer(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.McpServerKnowledgeSourceParams(KnowledgeSourceParams, discriminator='mcpServer'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.MCP_SERVER]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.PurviewSensitivityLabelInfo(_Model):
        color: Optional[str]
        display_name: Optional[str]
        is_encrypted: Optional[bool]
        priority: Optional[int]
        sensitivity_label_id: Optional[str]
        tool_tip: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                color: Optional[str] = ..., 
                display_name: Optional[str] = ..., 
                is_encrypted: Optional[bool] = ..., 
                priority: Optional[int] = ..., 
                sensitivity_label_id: Optional[str] = ..., 
                tool_tip: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.RemoteSharePointKnowledgeSourceParams(KnowledgeSourceParams, discriminator='remoteSharePoint'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        filter_expression_add_on: Optional[str]
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.REMOTE_SHARE_POINT]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                filter_expression_add_on: Optional[str] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.SearchIndexKnowledgeSourceParams(KnowledgeSourceParams, discriminator='searchIndex'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        filter_add_on: Optional[str]
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.SEARCH_INDEX]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        query_hint_overrides: Optional[SearchIndexKnowledgeSourceQueryHints]
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]
        topic_graph: Optional[VectorQueryTopicGraph]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                filter_add_on: Optional[str] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                query_hint_overrides: Optional[SearchIndexKnowledgeSourceQueryHints] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.ServedImage(_Model):
        image_id: Optional[str]
        image_path: str
        size_bytes: int

        @overload
        def __init__(
                self, 
                *, 
                image_id: Optional[str] = ..., 
                image_path: str, 
                size_bytes: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.SynchronizationState(_Model):
        errors: Optional[list[KnowledgeSourceSynchronizationError]]
        graph_statistics: Optional[KnowledgeSourceGraphStatistics]
        items_skipped: int
        items_updates_failed: int
        items_updates_processed: int
        start_time: datetime

        @overload
        def __init__(
                self, 
                *, 
                errors: Optional[list[KnowledgeSourceSynchronizationError]] = ..., 
                items_skipped: int, 
                items_updates_failed: int, 
                items_updates_processed: int, 
                start_time: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.WebKnowledgeSourceParams(KnowledgeSourceParams, discriminator='web'):
        always_query_source: bool
        count: Optional[int]
        enable_image_serving: bool
        fail_on_error: bool
        freshness: Optional[str]
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.WEB]
        knowledge_source_name: str
        language: Optional[str]
        market: Optional[str]
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                count: Optional[int] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                freshness: Optional[str] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                language: Optional[str] = ..., 
                market: Optional[str] = ..., 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.knowledgebases.models.WorkIQKnowledgeSourceParams(KnowledgeSourceParams, discriminator='workIQ'):
        always_query_source: bool
        enable_image_serving: bool
        fail_on_error: bool
        include_reference_source_data: bool
        include_references: bool
        kind: Literal[KnowledgeSourceKind.WORK_IQ]
        knowledge_source_name: str
        max_output_documents: int
        never_query_source: bool
        reranker_threshold: float
        results_processing: Union[str, KnowledgeSourceResultsProcessing]

        @overload
        def __init__(
                self, 
                *, 
                always_query_source: Optional[bool] = ..., 
                enable_image_serving: Optional[bool] = ..., 
                fail_on_error: Optional[bool] = ..., 
                include_reference_source_data: Optional[bool] = ..., 
                include_references: Optional[bool] = ..., 
                knowledge_source_name: str, 
                max_output_documents: Optional[int] = ..., 
                never_query_source: Optional[bool] = ..., 
                reranker_threshold: Optional[float] = ..., 
                results_processing: Optional[Union[str, KnowledgeSourceResultsProcessing]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.search.documents.knowledgebases.types

    class azure.search.documents.knowledgebases.types.AgentRuntimeGraphHydrateDocumentsParams(TypedDict, total=False):
        key "select": str
        key "top": int
        select: str
        top: int


    class azure.search.documents.knowledgebases.types.AgentRuntimeGraphParams(TypedDict, total=False):
        key "includeQuery": bool
        includeQuery: bool
        provenance: ForwardRef('AgentRuntimeGraphProvenanceParams', module='types')


    class azure.search.documents.knowledgebases.types.AgentRuntimeGraphProvenanceParams(TypedDict, total=False):
        key "kind": Union[str, KnowledgeSourceGraphProvenanceKind]
        hydrateDocuments: ForwardRef('AgentRuntimeGraphHydrateDocumentsParams', module='types')
        kind: Union[str, KnowledgeSourceGraphProvenanceKind]


    class azure.search.documents.knowledgebases.types.AzureBlobKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.AZURE_BLOB]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        graphParameters: ForwardRef('AgentRuntimeGraphParams', module='types')
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.AZURE_BLOB]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')


    class azure.search.documents.knowledgebases.types.FabricDataAgentKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.FABRIC_DATA_AGENT]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.FABRIC_DATA_AGENT]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.FabricOntologyKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.FABRIC_ONTOLOGY]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.FABRIC_ONTOLOGY]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.FileKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.FILE]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.FILE]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.IndexedOneLakeKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.INDEXED_ONELAKE]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.INDEXED_ONELAKE]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.IndexedSharePointKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.INDEXED_SHARE_POINT]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.INDEXED_SHARE_POINT]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.IndexedSqlKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.INDEXED_SQL]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.INDEXED_SQL]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.KnowledgeBaseImageContent(TypedDict, total=False):
        key "url": Required[str]
        url: str


    class azure.search.documents.knowledgebases.types.KnowledgeBaseMessage(TypedDict, total=False):
        key "content": Required[list[KnowledgeBaseMessageContent]]
        key "role": str
        content: list[KnowledgeBaseMessageContent]
        role: str


    class azure.search.documents.knowledgebases.types.KnowledgeBaseMessageContentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMAGE = "image"
        TEXT = "text"


    class azure.search.documents.knowledgebases.types.KnowledgeBaseMessageImageContent(TypedDict, total=False):
        key "image": Required[KnowledgeBaseImageContent]
        key "type": Required[Literal[KnowledgeBaseMessageContentType.IMAGE]]
        image: KnowledgeBaseImageContent
        type: Literal[KnowledgeBaseMessageContentType.IMAGE]


    class azure.search.documents.knowledgebases.types.KnowledgeBaseMessageTextContent(TypedDict, total=False):
        key "text": Required[str]
        key "type": Required[Literal[KnowledgeBaseMessageContentType.TEXT]]
        text: str
        type: Literal[KnowledgeBaseMessageContentType.TEXT]


    class azure.search.documents.knowledgebases.types.KnowledgeBaseRetrievalRequest(TypedDict, total=False):
        key "includeActivity": bool
        key "maxOutputDocuments": int
        key "maxOutputSize": int
        key "maxOutputSizeInTokens": int
        key "maxRuntimeInSeconds": int
        key "outputMode": Union[str, KnowledgeRetrievalOutputMode]
        key "toolName": str
        includeActivity: bool
        intents: list[KnowledgeRetrievalIntent]
        knowledgeSourceParams: list[KnowledgeSourceParams]
        maxOutputDocuments: int
        maxOutputSize: int
        maxOutputSizeInTokens: int
        maxRuntimeInSeconds: int
        messages: list[KnowledgeBaseMessage]
        outputMode: Union[str, KnowledgeRetrievalOutputMode]
        retrievalReasoningEffort: ForwardRef('KnowledgeRetrievalReasoningEffort', module='types')
        toolName: str


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalAutoReasoningEffort(TypedDict, total=False):
        key "kind": Required[Literal[KnowledgeRetrievalReasoningEffortKind.AUTO]]
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.AUTO]


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalIntent(TypedDict, total=False):
        key "search": Required[str]
        key "type": Required[Literal[KnowledgeRetrievalIntentType.SEMANTIC]]
        search: str
        type: Literal[KnowledgeRetrievalIntentType.SEMANTIC]


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalIntentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SEMANTIC = "semantic"


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalLowReasoningEffort(TypedDict, total=False):
        key "kind": Required[Literal[KnowledgeRetrievalReasoningEffortKind.LOW]]
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.LOW]


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalMediumReasoningEffort(TypedDict, total=False):
        key "kind": Required[Literal[KnowledgeRetrievalReasoningEffortKind.MEDIUM]]
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.MEDIUM]


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalMinimalReasoningEffort(TypedDict, total=False):
        key "kind": Required[Literal[KnowledgeRetrievalReasoningEffortKind.MINIMAL]]
        kind: Literal[KnowledgeRetrievalReasoningEffortKind.MINIMAL]


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalReasoningEffortKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "auto"
        LOW = "low"
        MEDIUM = "medium"
        MINIMAL = "minimal"


    class azure.search.documents.knowledgebases.types.KnowledgeRetrievalSemanticIntent(TypedDict, total=False):
        key "search": Required[str]
        key "type": Required[Literal[KnowledgeRetrievalIntentType.SEMANTIC]]
        search: str
        type: Literal[KnowledgeRetrievalIntentType.SEMANTIC]


    class azure.search.documents.knowledgebases.types.KnowledgeSourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_BLOB = "azureBlob"
        FABRIC_DATA_AGENT = "fabricDataAgent"
        FABRIC_ONTOLOGY = "fabricOntology"
        FILE = "file"
        INDEXED_ONELAKE = "indexedOneLake"
        INDEXED_SHARE_POINT = "indexedSharePoint"
        INDEXED_SQL = "indexedSql"
        MCP_SERVER = "mcpServer"
        REMOTE_SHARE_POINT = "remoteSharePoint"
        SEARCH_INDEX = "searchIndex"
        WEB = "web"
        WORK_IQ = "workIQ"


    class azure.search.documents.knowledgebases.types.McpServerKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.MCP_SERVER]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.MCP_SERVER]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.RemoteSharePointKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "filterExpressionAddOn": str
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.REMOTE_SHARE_POINT]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        filterExpressionAddOn: str
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.REMOTE_SHARE_POINT]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.SearchIndexKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "filterAddOn": str
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.SEARCH_INDEX]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "queryHintOverrides": SearchIndexKnowledgeSourceQueryHints
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        filterAddOn: str
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.SEARCH_INDEX]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        queryHintOverrides: SearchIndexKnowledgeSourceQueryHints
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')


    class azure.search.documents.knowledgebases.types.WebKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "count": int
        key "enableImageServing": bool
        key "failOnError": bool
        key "freshness": str
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.WEB]]
        key "knowledgeSourceName": Required[str]
        key "language": str
        key "market": str
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        count: int
        enableImageServing: bool
        failOnError: bool
        freshness: str
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.WEB]
        knowledgeSourceName: str
        language: str
        market: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


    class azure.search.documents.knowledgebases.types.WorkIQKnowledgeSourceParams(TypedDict, total=False):
        key "alwaysQuerySource": bool
        key "enableImageServing": bool
        key "failOnError": bool
        key "includeReferenceSourceData": bool
        key "includeReferences": bool
        key "kind": Required[Literal[KnowledgeSourceKind.WORK_IQ]]
        key "knowledgeSourceName": Required[str]
        key "maxOutputDocuments": int
        key "neverQuerySource": bool
        key "rerankerThreshold": float
        key "resultsProcessing": Union[str, KnowledgeSourceResultsProcessing]
        alwaysQuerySource: bool
        enableImageServing: bool
        failOnError: bool
        includeReferenceSourceData: bool
        includeReferences: bool
        kind: Literal[KnowledgeSourceKind.WORK_IQ]
        knowledgeSourceName: str
        maxOutputDocuments: int
        neverQuerySource: bool
        rerankerThreshold: float
        resultsProcessing: Union[str, KnowledgeSourceResultsProcessing]


namespace azure.search.documents.models

    class azure.search.documents.models.AgenticSearchDebugInfo(_Model):
        sub_queries: Optional[list[AgenticSearchSubQuery]]
        termination_reason: Optional[Union[str, AgenticSearchTerminationReason]]
        usage: Optional[AgenticSearchUsage]


    class azure.search.documents.models.AgenticSearchOptions(_Model):
        max_runtime_in_seconds: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_runtime_in_seconds: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.AgenticSearchSubQuery(_Model):
        iteration: int
        search: str


    class azure.search.documents.models.AgenticSearchTerminationReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MAX_RUNTIME_EXCEEDED = "maxRuntimeExceeded"
        MODEL_FAILED = "modelFailed"
        MODEL_STOPPED = "modelStopped"


    class azure.search.documents.models.AgenticSearchUsage(_Model):
        agentic_planning_tokens: int
        reasoning_tokens: int


    class azure.search.documents.models.AutocompleteItem(_Model):
        query_plus_text: str
        text: str


    class azure.search.documents.models.AutocompleteMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ONE_TERM = "oneTerm"
        ONE_TERM_WITH_CONTEXT = "oneTermWithContext"
        TWO_TERMS = "twoTerms"


    class azure.search.documents.models.BalancedVectorQueryTopicGraph(VectorQueryTopicGraph, discriminator='balanced'):
        kind: Literal[VectorSearchTopicGraphKind.BALANCED]
        min_diversity_pool_size: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                min_diversity_pool_size: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.DebugInfo(_Model):
        agentic: Optional[AgenticSearchDebugInfo]
        query_rewrites: Optional[QueryRewritesDebugInfo]


    class azure.search.documents.models.DiverseVectorQueryTopicGraph(VectorQueryTopicGraph, discriminator='diverse'):
        diversity_factor: Optional[float]
        kind: Literal[VectorSearchTopicGraphKind.DIVERSE]
        min_diversity_pool_size: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                diversity_factor: Optional[float] = ..., 
                min_diversity_pool_size: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.DocumentDebugInfo(_Model):
        inner_hits: Optional[dict[str, list[QueryResultDocumentInnerHit]]]
        semantic: Optional[SemanticDebugInfo]
        vectors: Optional[VectorsDebugInfo]


    class azure.search.documents.models.ErrorAdditionalInfo(_Model):
        info: Optional[dict[str, Any]]
        type: Optional[str]


    class azure.search.documents.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.search.documents.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.FacetResult(_Model):
        avg: Optional[float]
        cardinality: Optional[int]
        count: Optional[int]
        facets: Optional[dict[str, list[FacetResult]]]
        max: Optional[float]
        min: Optional[float]
        sum: Optional[float]


    class azure.search.documents.models.GraphQueryDiagnostic(_Model):
        code: Optional[str]
        message: Optional[str]
        phase: Optional[Union[str, GraphQueryDiagnosticPhase]]
        severity: Optional[Union[str, GraphQueryDiagnosticSeverity]]
        span: Optional[str]
        suggestions: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                message: Optional[str] = ..., 
                phase: Optional[Union[str, GraphQueryDiagnosticPhase]] = ..., 
                severity: Optional[Union[str, GraphQueryDiagnosticSeverity]] = ..., 
                span: Optional[str] = ..., 
                suggestions: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryDiagnosticPhase(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BIND = "bind"
        EXECUTION = "execution"
        PARSE = "parse"
        PLANNING = "planning"
        VALIDATION = "validation"


    class azure.search.documents.models.GraphQueryDiagnosticSeverity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ERROR = "error"
        INFO = "info"
        WARNING = "warning"


    class azure.search.documents.models.GraphQueryError(_Model):
        count: Optional[int]
        diagnostics: Optional[list[GraphQueryDiagnostic]]
        error: ErrorDetail
        explain: Optional[GraphQueryExplain]
        provenance_documents: Optional[GraphQueryProvenanceDocuments]
        statistics: Optional[GraphQueryStatistics]
        value: Optional[list[GraphQueryRow]]

        @overload
        def __init__(
                self, 
                *, 
                error: ErrorDetail
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryEvidence(_Model):
        chunk_id: Optional[str]
        confidence: Optional[GraphQueryEvidenceConfidence]
        edge_id: Optional[str]
        parent_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                chunk_id: Optional[str] = ..., 
                confidence: Optional[GraphQueryEvidenceConfidence] = ..., 
                edge_id: Optional[str] = ..., 
                parent_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryEvidenceConfidence(_Model):
        edge: Optional[float]
        object: Optional[float]
        predicate: Optional[float]
        subject: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                edge: Optional[float] = ..., 
                object: Optional[float] = ..., 
                predicate: Optional[float] = ..., 
                subject: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryEvidenceCount(_Model):
        relation: Optional[Union[str, GraphQueryEvidenceCountRelation]]
        value: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                relation: Optional[Union[str, GraphQueryEvidenceCountRelation]] = ..., 
                value: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryEvidenceCountRelation(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXACT = "exact"
        LOWER_BOUND = "lowerBound"


    class azure.search.documents.models.GraphQueryExecutionMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXECUTE = "execute"
        PLAN_ONLY = "planOnly"


    class azure.search.documents.models.GraphQueryExplain(_Model):


    class azure.search.documents.models.GraphQueryExplainStage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FULL = "full"
        LOGICAL_PLAN = "logicalPlan"
        OPTIMIZED_LOGICAL_PLAN = "optimizedLogicalPlan"
        PHYSICAL_PLAN = "physicalPlan"
        REQUEST_ATTRIBUTIONS = "requestAttributions"
        SEMANTIC_IR = "semanticIr"
        SYNTAX = "syntax"


    class azure.search.documents.models.GraphQueryProvenanceDocument(_Model):


    class azure.search.documents.models.GraphQueryProvenanceDocuments(_Model):


    class azure.search.documents.models.GraphQueryProvenanceHydrateDocumentsParameters(_Model):
        select: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                select: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryProvenanceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HYDRATE = "hydrate"
        IDS = "ids"


    class azure.search.documents.models.GraphQueryProvenanceParameters(_Model):
        hydrate_documents: Optional[GraphQueryProvenanceHydrateDocumentsParameters]
        kind: Union[str, GraphQueryProvenanceKind]
        max_evidence_per_row: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                hydrate_documents: Optional[GraphQueryProvenanceHydrateDocumentsParameters] = ..., 
                kind: Union[str, GraphQueryProvenanceKind], 
                max_evidence_per_row: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryResult(_Model):
        count: Optional[int]
        diagnostics: Optional[list[GraphQueryDiagnostic]]
        explain: Optional[GraphQueryExplain]
        provenance_documents: Optional[GraphQueryProvenanceDocuments]
        statistics: Optional[GraphQueryStatistics]
        value: list[GraphQueryRow]


    class azure.search.documents.models.GraphQueryRow(_Model):
        provenance: Optional[GraphQueryRowProvenance]


    class azure.search.documents.models.GraphQueryRowProvenance(_Model):
        evidence: Optional[list[GraphQueryEvidence]]
        evidence_count: Optional[GraphQueryEvidenceCount]
        kind: Optional[Union[str, GraphQueryProvenanceKind]]

        @overload
        def __init__(
                self, 
                *, 
                evidence: Optional[list[GraphQueryEvidence]] = ..., 
                evidence_count: Optional[GraphQueryEvidenceCount] = ..., 
                kind: Optional[Union[str, GraphQueryProvenanceKind]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.GraphQueryStatistics(_Model):
        documents_fetched: Optional[int]
        execution_mode: Optional[Union[str, GraphQueryExecutionMode]]
        is_estimated: Optional[bool]
        planning_ms: Optional[int]
        query_count: Optional[int]
        search_ms: Optional[int]
        total_ms: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                documents_fetched: Optional[int] = ..., 
                execution_mode: Optional[Union[str, GraphQueryExecutionMode]] = ..., 
                is_estimated: Optional[bool] = ..., 
                planning_ms: Optional[int] = ..., 
                query_count: Optional[int] = ..., 
                search_ms: Optional[int] = ..., 
                total_ms: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.HybridCountAndFacetMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COUNT_ALL_RESULTS = "countAllResults"
        COUNT_RETRIEVABLE_RESULTS = "countRetrievableResults"


    class azure.search.documents.models.HybridSearch(_Model):
        count_and_facet_mode: Optional[Union[str, HybridCountAndFacetMode]]
        max_text_recall_size: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                count_and_facet_mode: Optional[Union[str, HybridCountAndFacetMode]] = ..., 
                max_text_recall_size: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.IndexAction(_Model):
        action_type: Optional[Union[str, IndexActionType]]

        @overload
        def __init__(
                self, 
                *, 
                action_type: Optional[Union[str, IndexActionType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.IndexActionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DELETE = "delete"
        MERGE = "merge"
        MERGE_OR_UPLOAD = "mergeOrUpload"
        UPLOAD = "upload"


    class azure.search.documents.models.IndexDocumentsBatch(MutableMapping[str, Any]):
        property actions: List[IndexAction]

        def __init__(
                self, 
                *, 
                actions: Optional[List[IndexAction]] = ...
            ) -> None: ...

        def __repr__(self) -> str: ...

        def add_delete_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def add_merge_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def add_merge_or_upload_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def add_upload_actions(
                self, 
                *documents: Union[Dict[str, Any], List[Dict[str, Any]]], 
                **kwargs: Any
            ) -> List[IndexAction]: ...

        def dequeue_actions(self, **kwargs: Any) -> List[IndexAction]: ...

        def enqueue_actions(
                self, 
                new_actions: Union[IndexAction, List[IndexAction]], 
                **kwargs: Any
            ) -> None: ...


    class azure.search.documents.models.IndexingResult(_Model):
        error_message: Optional[str]
        key: str
        status_code: int
        succeeded: bool


    class azure.search.documents.models.LookupDocument(_Model):


    class azure.search.documents.models.NoneVectorQueryTopicGraph(VectorQueryTopicGraph, discriminator='none'):
        kind: Literal[VectorSearchTopicGraphKind.NONE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.OperationState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        FAILED = "Failed"
        NOT_STARTED = "NotStarted"
        RUNNING = "Running"
        SUCCEEDED = "Succeeded"


    class azure.search.documents.models.QueryAnswerResult(_Model):
        highlights: Optional[str]
        key: Optional[str]
        score: Optional[float]
        text: Optional[str]


    class azure.search.documents.models.QueryAnswerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXTRACTIVE = "extractive"
        NONE = "none"


    class azure.search.documents.models.QueryCaptionResult(_Model):
        highlights: Optional[str]
        text: Optional[str]


    class azure.search.documents.models.QueryCaptionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXTRACTIVE = "extractive"
        NONE = "none"


    class azure.search.documents.models.QueryDebugMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENTIC = "agentic"
        ALL = "all"
        DISABLED = "disabled"
        INNER_HITS = "innerHits"
        QUERY_REWRITES = "queryRewrites"
        SEMANTIC = "semantic"
        VECTOR = "vector"


    class azure.search.documents.models.QueryLanguage(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AR_EG = "ar-eg"
        AR_JO = "ar-jo"
        AR_KW = "ar-kw"
        AR_MA = "ar-ma"
        AR_SA = "ar-sa"
        BG_BG = "bg-bg"
        BN_IN = "bn-in"
        CA_ES = "ca-es"
        CS_CZ = "cs-cz"
        DA_DK = "da-dk"
        DE_DE = "de-de"
        EL_GR = "el-gr"
        EN_AU = "en-au"
        EN_CA = "en-ca"
        EN_GB = "en-gb"
        EN_IN = "en-in"
        EN_US = "en-us"
        ES_ES = "es-es"
        ES_MX = "es-mx"
        ET_EE = "et-ee"
        EU_ES = "eu-es"
        FA_AE = "fa-ae"
        FI_FI = "fi-fi"
        FR_CA = "fr-ca"
        FR_FR = "fr-fr"
        GA_IE = "ga-ie"
        GL_ES = "gl-es"
        GU_IN = "gu-in"
        HE_IL = "he-il"
        HI_IN = "hi-in"
        HR_BA = "hr-ba"
        HR_HR = "hr-hr"
        HU_HU = "hu-hu"
        HY_AM = "hy-am"
        ID_ID = "id-id"
        IS_IS = "is-is"
        IT_IT = "it-it"
        JA_JP = "ja-jp"
        KN_IN = "kn-in"
        KO_KR = "ko-kr"
        LT_LT = "lt-lt"
        LV_LV = "lv-lv"
        ML_IN = "ml-in"
        MR_IN = "mr-in"
        MS_BN = "ms-bn"
        MS_MY = "ms-my"
        NB_NO = "nb-no"
        NL_BE = "nl-be"
        NL_NL = "nl-nl"
        NONE = "none"
        NO_NO = "no-no"
        PA_IN = "pa-in"
        PL_PL = "pl-pl"
        PT_BR = "pt-br"
        PT_PT = "pt-pt"
        RO_RO = "ro-ro"
        RU_RU = "ru-ru"
        SK_SK = "sk-sk"
        SL_SL = "sl-sl"
        SR_BA = "sr-ba"
        SR_ME = "sr-me"
        SR_RS = "sr-rs"
        SV_SE = "sv-se"
        TA_IN = "ta-in"
        TE_IN = "te-in"
        TH_TH = "th-th"
        TR_TR = "tr-tr"
        UK_UA = "uk-ua"
        UR_PK = "ur-pk"
        VI_VN = "vi-vn"
        ZH_CN = "zh-cn"
        ZH_TW = "zh-tw"


    class azure.search.documents.models.QueryResultDocumentInnerHit(_Model):
        ordinal: Optional[int]
        vectors: Optional[list[dict[str, SingleVectorFieldResult]]]


    class azure.search.documents.models.QueryResultDocumentRerankerInput(_Model):
        content: Optional[str]
        keywords: Optional[str]
        title: Optional[str]


    class azure.search.documents.models.QueryResultDocumentSemanticField(_Model):
        name: Optional[str]
        state: Optional[Union[str, SemanticFieldState]]


    class azure.search.documents.models.QueryResultDocumentSubscores(_Model):
        document_boost: Optional[float]
        text: Optional[TextResult]
        vectors: Optional[list[dict[str, SingleVectorFieldResult]]]


    class azure.search.documents.models.QueryRewritesDebugInfo(_Model):
        text: Optional[QueryRewritesValuesDebugInfo]
        vectors: Optional[list[QueryRewritesValuesDebugInfo]]


    class azure.search.documents.models.QueryRewritesType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GENERATIVE = "generative"
        NONE = "none"


    class azure.search.documents.models.QueryRewritesValuesDebugInfo(_Model):
        input_query: Optional[str]
        rewrites: Optional[list[str]]


    class azure.search.documents.models.QuerySpellerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LEXICON = "lexicon"
        NONE = "none"


    class azure.search.documents.models.QueryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENTIC = "agentic"
        FULL = "full"
        SEMANTIC = "semantic"
        SIMPLE = "simple"


    class azure.search.documents.models.ScoringStatistics(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GLOBAL = "global"
        LOCAL = "local"


    class azure.search.documents.models.SearchMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALL = "all"
        ANY = "any"


    class azure.search.documents.models.SearchResult(_Model):
        captions: Optional[list[QueryCaptionResult]]
        document_debug_info: Optional[DocumentDebugInfo]
        highlights: Optional[dict[str, list[str]]]
        reranker_boosted_score: Optional[float]
        reranker_score: Optional[float]
        score: float


    class azure.search.documents.models.SearchScoreThreshold(VectorThreshold, discriminator='searchScore'):
        kind: Literal[VectorThresholdKind.SEARCH_SCORE]
        value: float

        @overload
        def __init__(
                self, 
                *, 
                value: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.SemanticDebugInfo(_Model):
        content_fields: Optional[list[QueryResultDocumentSemanticField]]
        keyword_fields: Optional[list[QueryResultDocumentSemanticField]]
        reranker_input: Optional[QueryResultDocumentRerankerInput]
        title_field: Optional[QueryResultDocumentSemanticField]


    class azure.search.documents.models.SemanticErrorMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FAIL = "fail"
        PARTIAL = "partial"


    class azure.search.documents.models.SemanticErrorReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CAPACITY_OVERLOADED = "capacityOverloaded"
        MAX_WAIT_EXCEEDED = "maxWaitExceeded"
        TRANSIENT = "transient"


    class azure.search.documents.models.SemanticFieldState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PARTIAL = "partial"
        UNUSED = "unused"
        USED = "used"


    class azure.search.documents.models.SemanticQueryRewritesResultType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ORIGINAL_QUERY_ONLY = "originalQueryOnly"


    class azure.search.documents.models.SemanticSearchResultsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BASE_RESULTS = "baseResults"
        RERANKED_RESULTS = "rerankedResults"


    class azure.search.documents.models.SingleVectorFieldResult(_Model):
        search_score: Optional[float]
        vector_similarity: Optional[float]


    class azure.search.documents.models.SuggestResult(_Model):
        text: str


    class azure.search.documents.models.TextResult(_Model):
        search_score: Optional[float]


    class azure.search.documents.models.VectorFilterMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        POST_FILTER = "postFilter"
        PRE_FILTER = "preFilter"
        STRICT_POST_FILTER = "strictPostFilter"


    class azure.search.documents.models.VectorQuery(_Model):
        exhaustive: Optional[bool]
        fields: Optional[str]
        filter_override: Optional[str]
        k_nearest_neighbors: Optional[int]
        kind: str
        oversampling: Optional[float]
        per_document_vector_limit: Optional[int]
        threshold: Optional[VectorThreshold]
        topic_graph: Optional[VectorQueryTopicGraph]
        weight: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                exhaustive: Optional[bool] = ..., 
                fields: Optional[str] = ..., 
                filter_override: Optional[str] = ..., 
                k_nearest_neighbors: Optional[int] = ..., 
                kind: str, 
                oversampling: Optional[float] = ..., 
                per_document_vector_limit: Optional[int] = ..., 
                threshold: Optional[VectorThreshold] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ..., 
                weight: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorQueryKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMAGE_BINARY = "imageBinary"
        IMAGE_URL = "imageUrl"
        TEXT = "text"
        VECTOR = "vector"


    class azure.search.documents.models.VectorQueryTopicGraph(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorSearchTopicGraphKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BALANCED = "balanced"
        DIVERSE = "diverse"
        NONE = "none"


    class azure.search.documents.models.VectorSimilarityThreshold(VectorThreshold, discriminator='vectorSimilarity'):
        kind: Literal[VectorThresholdKind.VECTOR_SIMILARITY]
        value: float

        @overload
        def __init__(
                self, 
                *, 
                value: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorThreshold(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorThresholdKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SEARCH_SCORE = "searchScore"
        VECTOR_SIMILARITY = "vectorSimilarity"


    class azure.search.documents.models.VectorizableImageBinaryQuery(VectorQuery, discriminator='imageBinary'):
        base64_image: Optional[str]
        exhaustive: bool
        fields: str
        filter_override: str
        k_nearest_neighbors: int
        kind: Literal[VectorQueryKind.IMAGE_BINARY]
        oversampling: float
        per_document_vector_limit: int
        threshold: VectorThreshold
        topic_graph: VectorQueryTopicGraph
        weight: float

        @overload
        def __init__(
                self, 
                *, 
                base64_image: Optional[str] = ..., 
                exhaustive: Optional[bool] = ..., 
                fields: Optional[str] = ..., 
                filter_override: Optional[str] = ..., 
                k_nearest_neighbors: Optional[int] = ..., 
                oversampling: Optional[float] = ..., 
                per_document_vector_limit: Optional[int] = ..., 
                threshold: Optional[VectorThreshold] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ..., 
                weight: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorizableImageUrlQuery(VectorQuery, discriminator='imageUrl'):
        exhaustive: bool
        fields: str
        filter_override: str
        k_nearest_neighbors: int
        kind: Literal[VectorQueryKind.IMAGE_URL]
        oversampling: float
        per_document_vector_limit: int
        threshold: VectorThreshold
        topic_graph: VectorQueryTopicGraph
        url: Optional[str]
        weight: float

        @overload
        def __init__(
                self, 
                *, 
                exhaustive: Optional[bool] = ..., 
                fields: Optional[str] = ..., 
                filter_override: Optional[str] = ..., 
                k_nearest_neighbors: Optional[int] = ..., 
                oversampling: Optional[float] = ..., 
                per_document_vector_limit: Optional[int] = ..., 
                threshold: Optional[VectorThreshold] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ..., 
                url: Optional[str] = ..., 
                weight: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorizableTextQuery(VectorQuery, discriminator='text'):
        exhaustive: bool
        fields: str
        filter_override: str
        k_nearest_neighbors: int
        kind: Literal[VectorQueryKind.TEXT]
        oversampling: float
        per_document_vector_limit: int
        query_rewrites: Optional[Union[str, QueryRewritesType]]
        text: str
        threshold: VectorThreshold
        topic_graph: VectorQueryTopicGraph
        weight: float

        @overload
        def __init__(
                self, 
                *, 
                exhaustive: Optional[bool] = ..., 
                fields: Optional[str] = ..., 
                filter_override: Optional[str] = ..., 
                k_nearest_neighbors: Optional[int] = ..., 
                oversampling: Optional[float] = ..., 
                per_document_vector_limit: Optional[int] = ..., 
                query_rewrites: Optional[Union[str, QueryRewritesType]] = ..., 
                text: str, 
                threshold: Optional[VectorThreshold] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ..., 
                weight: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorizedQuery(VectorQuery, discriminator='vector'):
        exhaustive: bool
        fields: str
        filter_override: str
        k_nearest_neighbors: int
        kind: Literal[VectorQueryKind.VECTOR]
        oversampling: float
        per_document_vector_limit: int
        threshold: VectorThreshold
        topic_graph: VectorQueryTopicGraph
        vector: list[float]
        weight: float

        @overload
        def __init__(
                self, 
                *, 
                exhaustive: Optional[bool] = ..., 
                fields: Optional[str] = ..., 
                filter_override: Optional[str] = ..., 
                k_nearest_neighbors: Optional[int] = ..., 
                oversampling: Optional[float] = ..., 
                per_document_vector_limit: Optional[int] = ..., 
                threshold: Optional[VectorThreshold] = ..., 
                topic_graph: Optional[VectorQueryTopicGraph] = ..., 
                vector: list[float], 
                weight: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.search.documents.models.VectorsDebugInfo(_Model):
        subscores: Optional[QueryResultDocumentSubscores]


namespace azure.search.documents.types

    class azure.search.documents.types.AgenticSearchOptions(TypedDict, total=False):
        key "maxRuntimeInSeconds": int
        maxRuntimeInSeconds: int


    class azure.search.documents.types.AutocompletePostRequest(TypedDict, total=False):
        key "autocompleteMode": Union[str, AutocompleteMode]
        key "filter": str
        key "fuzzy": bool
        key "highlightPostTag": str
        key "highlightPreTag": str
        key "minimumCoverage": float
        key "search": Required[str]
        key "suggesterName": Required[str]
        key "top": int
        autocompleteMode: Union[str, AutocompleteMode]
        filter: str
        fuzzy: bool
        highlightPostTag: str
        highlightPreTag: str
        minimumCoverage: float
        search: str
        searchFields: list[str]
        suggesterName: str
        top: int


    class azure.search.documents.types.BalancedVectorQueryTopicGraph(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchTopicGraphKind.BALANCED]]
        key "minDiversityPoolSize": int
        kind: Literal[VectorSearchTopicGraphKind.BALANCED]
        minDiversityPoolSize: int


    class azure.search.documents.types.DiverseVectorQueryTopicGraph(TypedDict, total=False):
        key "diversityFactor": float
        key "kind": Required[Literal[VectorSearchTopicGraphKind.DIVERSE]]
        key "minDiversityPoolSize": int
        diversityFactor: float
        kind: Literal[VectorSearchTopicGraphKind.DIVERSE]
        minDiversityPoolSize: int


    class azure.search.documents.types.GraphQueryProvenanceHydrateDocumentsParameters(TypedDict, total=False):
        key "select": str
        select: str


    class azure.search.documents.types.GraphQueryProvenanceParameters(TypedDict, total=False):
        key "kind": Required[Union[str, GraphQueryProvenanceKind]]
        key "maxEvidencePerRow": int
        hydrateDocuments: ForwardRef('GraphQueryProvenanceHydrateDocumentsParameters', module='types')
        kind: Union[str, GraphQueryProvenanceKind]
        maxEvidencePerRow: int


    class azure.search.documents.types.GraphRequest(TypedDict, total=False):
        key "executionMode": Union[str, GraphQueryExecutionMode]
        key "filter": str
        key "gql": Required[str]
        key "includeDiagnostics": bool
        key "includeStatistics": bool
        key "search": str
        executionMode: Union[str, GraphQueryExecutionMode]
        explain: list[Union[str, GraphQueryExplainStage]]
        filter: str
        gql: str
        includeDiagnostics: bool
        includeStatistics: bool
        provenance: ForwardRef('GraphQueryProvenanceParameters', module='types')
        search: str
        vectorQueries: list[VectorQuery]


    class azure.search.documents.types.HybridSearch(TypedDict, total=False):
        key "countAndFacetMode": Union[str, HybridCountAndFacetMode]
        key "maxTextRecallSize": int
        countAndFacetMode: Union[str, HybridCountAndFacetMode]
        maxTextRecallSize: int


    class azure.search.documents.types.IndexAction(TypedDict):
        key "@search.action": Union[str, IndexActionType]
        ``@search.action``: Union[str, IndexActionType]


    class azure.search.documents.types.IndexDocumentsBatch(TypedDict, total=False):
        key "value": Required[list[IndexAction]]
        value: list[IndexAction]


    class azure.search.documents.types.NoneVectorQueryTopicGraph(TypedDict, total=False):
        key "kind": Required[Literal[VectorSearchTopicGraphKind.NONE]]
        kind: Literal[VectorSearchTopicGraphKind.NONE]


    class azure.search.documents.types.SearchPostRequest(TypedDict, total=False):
        key "answers": Union[str, QueryAnswerType]
        key "captions": Union[str, QueryCaptionType]
        key "count": bool
        key "debug": Union[str, QueryDebugMode]
        key "filter": str
        key "highlightPostTag": str
        key "highlightPreTag": str
        key "minimumCoverage": float
        key "moreLikeThis": str
        key "queryLanguage": Union[str, QueryLanguage]
        key "queryRewrites": Union[str, QueryRewritesType]
        key "queryType": Union[str, QueryType]
        key "scoringProfile": str
        key "scoringStatistics": Union[str, ScoringStatistics]
        key "search": str
        key "searchMode": Union[str, SearchMode]
        key "semanticConfiguration": str
        key "semanticErrorHandling": Union[str, SemanticErrorMode]
        key "semanticMaxWaitInMilliseconds": int
        key "semanticQuery": str
        key "sessionId": str
        key "skip": int
        key "speller": Union[str, QuerySpellerType]
        key "top": int
        key "vectorFilterMode": Union[str, VectorFilterMode]
        agenticOptions: ForwardRef('AgenticSearchOptions', module='types')
        answers: Union[str, QueryAnswerType]
        captions: Union[str, QueryCaptionType]
        count: bool
        debug: Union[str, QueryDebugMode]
        facets: list[str]
        filter: str
        highlight: list[str]
        highlightPostTag: str
        highlightPreTag: str
        hybridSearch: ForwardRef('HybridSearch', module='types')
        minimumCoverage: float
        moreLikeThis: str
        orderby: list[str]
        queryLanguage: Union[str, QueryLanguage]
        queryRewrites: Union[str, QueryRewritesType]
        queryType: Union[str, QueryType]
        scoringParameters: list[str]
        scoringProfile: str
        scoringStatistics: Union[str, ScoringStatistics]
        search: str
        searchFields: list[str]
        searchMode: Union[str, SearchMode]
        select: list[str]
        semanticConfiguration: str
        semanticErrorHandling: Union[str, SemanticErrorMode]
        semanticFields: list[str]
        semanticMaxWaitInMilliseconds: int
        semanticQuery: str
        sessionId: str
        skip: int
        speller: Union[str, QuerySpellerType]
        top: int
        vectorFilterMode: Union[str, VectorFilterMode]
        vectorQueries: list[VectorQuery]


    class azure.search.documents.types.SearchScoreThreshold(TypedDict, total=False):
        key "kind": Required[Literal[VectorThresholdKind.SEARCH_SCORE]]
        key "value": Required[float]
        kind: Literal[VectorThresholdKind.SEARCH_SCORE]
        value: float


    class azure.search.documents.types.SuggestPostRequest(TypedDict, total=False):
        key "filter": str
        key "fuzzy": bool
        key "highlightPostTag": str
        key "highlightPreTag": str
        key "minimumCoverage": float
        key "search": Required[str]
        key "suggesterName": Required[str]
        key "top": int
        filter: str
        fuzzy: bool
        highlightPostTag: str
        highlightPreTag: str
        minimumCoverage: float
        orderby: list[str]
        search: str
        searchFields: list[str]
        select: list[str]
        suggesterName: str
        top: int


    class azure.search.documents.types.VectorQueryKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMAGE_BINARY = "imageBinary"
        IMAGE_URL = "imageUrl"
        TEXT = "text"
        VECTOR = "vector"


    class azure.search.documents.types.VectorSearchTopicGraphKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BALANCED = "balanced"
        DIVERSE = "diverse"
        NONE = "none"


    class azure.search.documents.types.VectorSimilarityThreshold(TypedDict, total=False):
        key "kind": Required[Literal[VectorThresholdKind.VECTOR_SIMILARITY]]
        key "value": Required[float]
        kind: Literal[VectorThresholdKind.VECTOR_SIMILARITY]
        value: float


    class azure.search.documents.types.VectorThresholdKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SEARCH_SCORE = "searchScore"
        VECTOR_SIMILARITY = "vectorSimilarity"


    class azure.search.documents.types.VectorizableImageBinaryQuery(TypedDict, total=False):
        key "base64Image": str
        key "exhaustive": bool
        key "fields": str
        key "filterOverride": str
        key "k": int
        key "kind": Required[Literal[VectorQueryKind.IMAGE_BINARY]]
        key "oversampling": float
        key "perDocumentVectorLimit": int
        key "weight": float
        base64Image: str
        exhaustive: bool
        fields: str
        filterOverride: str
        k: int
        kind: Literal[VectorQueryKind.IMAGE_BINARY]
        oversampling: float
        perDocumentVectorLimit: int
        threshold: ForwardRef('VectorThreshold', module='types')
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')
        weight: float


    class azure.search.documents.types.VectorizableImageUrlQuery(TypedDict, total=False):
        key "exhaustive": bool
        key "fields": str
        key "filterOverride": str
        key "k": int
        key "kind": Required[Literal[VectorQueryKind.IMAGE_URL]]
        key "oversampling": float
        key "perDocumentVectorLimit": int
        key "url": str
        key "weight": float
        exhaustive: bool
        fields: str
        filterOverride: str
        k: int
        kind: Literal[VectorQueryKind.IMAGE_URL]
        oversampling: float
        perDocumentVectorLimit: int
        threshold: ForwardRef('VectorThreshold', module='types')
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')
        url: str
        weight: float


    class azure.search.documents.types.VectorizableTextQuery(TypedDict, total=False):
        key "exhaustive": bool
        key "fields": str
        key "filterOverride": str
        key "k": int
        key "kind": Required[Literal[VectorQueryKind.TEXT]]
        key "oversampling": float
        key "perDocumentVectorLimit": int
        key "queryRewrites": Union[str, QueryRewritesType]
        key "text": Required[str]
        key "weight": float
        exhaustive: bool
        fields: str
        filterOverride: str
        k: int
        kind: Literal[VectorQueryKind.TEXT]
        oversampling: float
        perDocumentVectorLimit: int
        queryRewrites: Union[str, QueryRewritesType]
        text: str
        threshold: ForwardRef('VectorThreshold', module='types')
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')
        weight: float


    class azure.search.documents.types.VectorizedQuery(TypedDict, total=False):
        key "exhaustive": bool
        key "fields": str
        key "filterOverride": str
        key "k": int
        key "kind": Required[Literal[VectorQueryKind.VECTOR]]
        key "oversampling": float
        key "perDocumentVectorLimit": int
        key "vector": Required[list[float]]
        key "weight": float
        exhaustive: bool
        fields: str
        filterOverride: str
        k: int
        kind: Literal[VectorQueryKind.VECTOR]
        oversampling: float
        perDocumentVectorLimit: int
        threshold: ForwardRef('VectorThreshold', module='types')
        topicGraph: ForwardRef('VectorQueryTopicGraph', module='types')
        vector: list[float]
        weight: float


```