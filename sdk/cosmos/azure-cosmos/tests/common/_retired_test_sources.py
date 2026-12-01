# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Approved original-test retirements and their retained Rust regression cases.

Source comments remain historical provenance. Only these explicit retirements
may resolve to retained tests instead of a live original.
"""

# Historical lanes from ed9fa78ef7b2e550e94da3448cda13a9f84bd58f,
# not the replacement tests' current decorators.
RETIRED_DATABASE_SOURCE_MARKERS = {
    "tests/test_auto_scale.py::TestAutoScale.test_autoscale_replace_throughput": frozenset({"cosmosLong"}),
    "tests/test_auto_scale_async.py::TestAutoScaleAsync.test_replace_throughput_async": frozenset({"cosmosLong"}),
    "tests/test_auto_scale.py::TestAutoScale.test_autoscale_create_database": frozenset({"cosmosLong"}),
    "tests/test_auto_scale_async.py::TestAutoScaleAsync.test_autoscale_create_database_async": frozenset({"cosmosLong"}),
    "tests/test_crud_database.py::TestCRUDDatabaseOperations.test_database_level_offer_throughput": frozenset({"cosmosLong"}),
    "tests/test_crud_database_async.py::TestCRUDDatabaseOperationsAsync.test_database_level_offer_throughput_async": frozenset({"cosmosLong"}),
    "tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled.test_database_level_offer_throughput": frozenset({"cosmosLong", "cosmosAADLong"}),
    "tests/test_crud_response_payload_on_write_disabled_async.py::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_database_level_offer_throughput_async": frozenset({"cosmosLong", "cosmosAADLong"}),
}

RETIRED_THROUGHPUT_SOURCES = {
    "tests/test_auto_scale.py::TestAutoScale.test_autoscale_create_container": (
        "tests/get_container_throughput/sync/test_auto_scale.py"
        "::TestAutoScale.test_autoscale_create_container_rust"
    ),
    "tests/test_auto_scale.py::TestAutoScale.test_autoscale_create_database": (
        "tests/get_database_throughput/sync/test_auto_scale.py"
        "::TestAutoScale.test_autoscale_create_database_rust"
    ),
    "tests/test_auto_scale.py::TestAutoScale.test_autoscale_replace_throughput": (
        "tests/replace_database_throughput/sync/test_auto_scale.py"
        "::TestAutoScale.test_autoscale_replace_throughput_rust"
    ),
    "tests/test_auto_scale_async.py::TestAutoScaleAsync.test_autoscale_create_container_async": (
        "tests/get_container_throughput/aio/test_auto_scale_async.py"
        "::TestAutoScaleAsync.test_autoscale_create_container_async_rust"
    ),
    "tests/test_auto_scale_async.py::TestAutoScaleAsync.test_autoscale_create_database_async": (
        "tests/get_database_throughput/aio/test_auto_scale.py"
        "::TestAutoScaleAsync.test_autoscale_create_database_async_rust"
    ),
    "tests/test_auto_scale_async.py::TestAutoScaleAsync.test_replace_throughput_async": (
        "tests/replace_database_throughput/aio/test_auto_scale.py"
        "::TestAutoScaleAsync.test_replace_throughput_async_rust"
    ),
    "tests/test_backwards_compatibility.py::TestBackwardsCompatibility.test_offer_methods": (
        "tests/get_container_throughput/sync/test_backwards_compatibility.py"
        "::TestBackwardsCompatibility.test_offer_methods_rust"
    ),
    (
        "tests/test_container_properties_cache.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate"
    ): (
        "tests/get_container_throughput/sync/test_container_properties_cache.py"
        "::TestContainerPropertiesCache.test_offer_throughput_container_recreate_rust"
    ),
    (
        "tests/test_container_properties_cache.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate_sub_partition"
    ): (
        "tests/get_container_throughput/sync/test_container_properties_cache.py"
        "::TestContainerPropertiesCache.test_offer_throughput_container_recreate_sub_partition_rust"
    ),
    (
        "tests/test_container_properties_cache_async.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate_async"
    ): (
        "tests/get_container_throughput/aio/test_container_properties_cache.py"
        "::TestContainerPropertiesCacheAsync.test_offer_throughput_container_recreate_async_rust"
    ),
    (
        "tests/test_container_properties_cache_async.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate_sub_partition_async"
    ): (
        "tests/get_container_throughput/aio/test_container_properties_cache.py"
        "::TestContainerPropertiesCacheAsync.test_offer_throughput_container_recreate_sub_partition_async_rust"
    ),
    "tests/test_cosmos_responses.py::TestCosmosResponses.test_container_replace_throughput": (
        "tests/get_database_throughput/sync/test_cosmos_responses.py"
        "::TestCosmosResponses.test_container_replace_throughput_rust"
    ),
    "tests/test_cosmos_responses.py::TestCosmosResponses.test_database_replace_throughput": (
        "tests/get_database_throughput/sync/test_cosmos_responses.py"
        "::TestCosmosResponses.test_database_replace_throughput_rust"
    ),
    "tests/test_cosmos_responses_async.py::TestCosmosResponsesAsync.test_container_replace_throughput_async": (
        "tests/get_database_throughput/aio/test_cosmos_responses.py"
        "::TestCosmosResponsesAsync.test_container_replace_throughput_async_rust"
    ),
    "tests/test_cosmos_responses_async.py::TestCosmosResponsesAsync.test_database_replace_throughput_async": (
        "tests/get_database_throughput/aio/test_cosmos_responses.py"
        "::TestCosmosResponsesAsync.test_database_replace_throughput_async_rust"
    ),
    "tests/test_crud_container.py::TestCRUDContainerOperations.test_offer_read_and_query": (
        "tests/get_container_throughput/sync/test_crud_container.py"
        "::TestCRUDContainerOperations.test_offer_read_and_query_rust"
    ),
    "tests/test_crud_container.py::TestCRUDContainerOperations.test_offer_replace": (
        "tests/get_container_throughput/sync/test_crud_container.py"
        "::TestCRUDContainerOperations.test_offer_replace_rust"
    ),
    "tests/test_crud_container.py::TestCRUDContainerOperations.test_replace_throughput_offer_with_int": (
        "tests/replace_throughput/sync/test_crud_container.py"
        "::TestCRUDContainerOperations.test_replace_throughput_offer_with_int_rust"
    ),
    "tests/test_crud_container.py::TestCRUDContainerOperations.test_replace_throughput_offer_with_object": (
        "tests/replace_throughput/sync/test_crud_container.py"
        "::TestCRUDContainerOperations.test_replace_throughput_offer_with_object_rust"
    ),
    (
        "tests/test_crud_container.py::TestCRUDContainerOperations"
        ".test_negative_replace_throughput_with_all_configs_set"
    ): (
        "tests/replace_throughput/sync/test_crud_container.py"
        "::TestCRUDContainerOperations.test_negative_replace_throughput_with_all_configs_set_rust"
    ),
    "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_offer_read_and_query_async": (
        "tests/get_container_throughput/aio/test_crud_container_async.py"
        "::TestCRUDContainerOperationsAsync.test_offer_read_and_query_async_rust"
    ),
    "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_offer_replace_async": (
        "tests/get_container_throughput/aio/test_crud_container_async.py"
        "::TestCRUDContainerOperationsAsync.test_offer_replace_async_rust"
    ),
    "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_replace_throughput_offer_with_int": (
        "tests/replace_throughput/aio/test_crud_container_async.py"
        "::TestCRUDContainerOperationsAsync.test_replace_throughput_offer_with_int_rust"
    ),
    "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_replace_throughput_offer_with_object": (
        "tests/replace_throughput/aio/test_crud_container_async.py"
        "::TestCRUDContainerOperationsAsync.test_replace_throughput_offer_with_object_rust"
    ),
    (
        "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync"
        ".test_negative_replace_throughput_with_all_configs_set"
    ): (
        "tests/replace_throughput/aio/test_crud_container_async.py"
        "::TestCRUDContainerOperationsAsync.test_negative_replace_throughput_with_all_configs_set_rust"
    ),
    "tests/test_crud_database.py::TestCRUDDatabaseOperations.test_database_level_offer_throughput": (
        "tests/get_database_throughput/sync/test_crud_database.py"
        "::TestCRUDDatabaseOperations.test_database_level_offer_throughput_rust"
    ),
    "tests/test_crud_database_async.py::TestCRUDDatabaseOperationsAsync.test_database_level_offer_throughput_async": (
        "tests/get_database_throughput/aio/test_crud_database.py"
        "::TestCRUDDatabaseOperationsAsync.test_database_level_offer_throughput_async_rust"
    ),
    (
        "tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled"
        ".test_database_level_offer_throughput"
    ): (
        "tests/get_database_throughput/sync/test_crud_response_payload_on_write_disabled.py"
        "::TestCRUDOperationsResponsePayloadOnWriteDisabled.test_database_level_offer_throughput_rust"
    ),
    (
        "tests/test_crud_response_payload_on_write_disabled_async.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_database_level_offer_throughput_async"
    ): (
        "tests/get_database_throughput/aio/test_crud_response_payload_on_write_disabled.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_database_level_offer_throughput_async_rust"
    ),
    (
        "tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled"
        ".test_offer_read_and_query"
    ): (
        "tests/get_container_throughput/sync/test_crud_response_payload_on_write_disabled.py"
        "::TestCRUDOperationsResponsePayloadOnWriteDisabled.test_offer_read_and_query_rust"
    ),
    (
        "tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled"
        ".test_offer_replace"
    ): (
        "tests/get_container_throughput/sync/test_crud_response_payload_on_write_disabled.py"
        "::TestCRUDOperationsResponsePayloadOnWriteDisabled.test_offer_replace_rust"
    ),
    (
        "tests/test_crud_response_payload_on_write_disabled_async.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_offer_read_and_query_async"
    ): (
        "tests/get_container_throughput/aio/test_crud_response_payload_on_write_disabled.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_offer_read_and_query_async_rust"
    ),
    (
        "tests/test_crud_response_payload_on_write_disabled_async.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_offer_replace_async"
    ): (
        "tests/get_container_throughput/aio/test_crud_response_payload_on_write_disabled.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_offer_replace_async_rust"
    ),
}

RETIRED_SESSION_TOKEN_SOURCES = {
    "tests/test_session_token_helpers.py::TestSessionTokenHelpers.test_get_session_token_update": (
        "tests/get_latest_session_token/sync/test_session_token_helpers_owned.py"
        "::TestSessionTokenHelpers.test_get_session_token_update_rust"
    ),
    "tests/test_session_token_helpers.py::TestSessionTokenHelpers.test_many_session_tokens_update_same_range": (
        "tests/get_latest_session_token/sync/test_session_token_helpers_owned.py"
        "::TestSessionTokenHelpers.test_many_session_tokens_update_same_range_rust"
    ),
    "tests/test_session_token_helpers.py::TestSessionTokenHelpers.test_many_session_tokens_update": (
        "tests/get_latest_session_token/sync/test_session_token_helpers_owned.py"
        "::TestSessionTokenHelpers.test_many_session_tokens_update_rust"
    ),
    "tests/test_session_token_helpers.py::TestSessionTokenHelpers.test_simulated_splits_merges": (
        "tests/get_latest_session_token/sync/test_session_token_helpers_owned.py"
        "::TestSessionTokenHelpers.test_simulated_splits_merges_rust"
    ),
    "tests/test_session_token_helpers.py::TestSessionTokenHelpers.test_invalid_feed_range": (
        "tests/get_latest_session_token/sync/test_session_token_helpers_owned.py"
        "::TestSessionTokenHelpers.test_invalid_feed_range_rust"
    ),
}

# Data provenance is separate from retired test methods.
RETIRED_SESSION_TOKEN_SUPPORT_SOURCES = {
    "tests/test_session_token_helpers.py::create_split_ranges": (
        "tests/get_latest_session_token/_fixtures.py::create_split_ranges"
    ),
}

RETIRED_QUERY_SOURCES = {
    f"tests/{filename}::{class_name}.{method}": (
        f"tests/query_items/{surface}/{filename}::{class_name}.{method}_rust"
    )
    for surface, filename, class_name, methods in (
        ("sync", "test_query.py", "TestQuery", (
            "test_query_items_with_parameters_none",
            "test_query_pagination_with_max_item_count",
            "test_offset_limit",
            "test_distinct",
            "test_partition_scoped_count_is_index_only",
            "test_value_max_query_results",
            "test_populate_query_metrics",
            "test_populate_index_metrics",
            "test_populate_query_advice",
            "test_paging_with_continuation_token",
            "test_cross_partition_query_with_continuation_token",
            "test_continuation_token_size_limit_query",
        )),
        ("aio", "test_query_async.py", "TestQueryAsync", (
            "test_offset_limit_async",
            "test_distinct_async",
            "test_partition_scoped_count_is_index_only_async",
            "test_value_max_query_results_async",
            "test_populate_query_metrics_async",
            "test_populate_index_metrics_async",
            "test_populate_query_advice_async",
            "test_paging_with_continuation_token_async",
            "test_cross_partition_query_with_continuation_token_async",
            "test_continuation_token_size_limit_query_async",
        )),
        ("sync", "test_none_options.py", "TestNoneOptions", (
            "test_container_query_items_none_options_partition",
        )),
        ("aio", "test_none_options_async.py", "TestNoneOptionsAsync", (
            "test_container_query_items_none_options_partition_async",
        )),
        ("sync", "test_orderby.py", "TestCrossPartitionTopOrderBy", (
            "test_orderby_top_query",
        )),
        ("sync", "test_query_feed_range.py", "TestQueryFeedRange", (
            "test_query_value_sum_across_full_feed_range_still_sums",
            "test_query_value_min_across_full_feed_range_returns_scalar",
            "test_query_with_avg_aggregate_single_partition_feed_range_succeeds",
        )),
        ("aio", "test_query_feed_range_async.py", "TestQueryFeedRangeAsync", (
            "test_query_value_sum_across_full_feed_range_still_sums_async",
            "test_query_value_min_across_full_feed_range_returns_scalar_async",
            "test_query_with_avg_aggregate_single_partition_feed_range_succeeds_async",
        )),
        ("sync", "test_query_feed_range_multipartition.py", "TestFeedRangeMultiPartition", (
            "test_prefix_partition_key_query_pagination_resume",
        )),
        ("aio", "test_query_feed_range_multipartition_async.py", "TestFeedRangeMultiPartitionAsync", (
            "test_prefix_partition_key_query_pagination_resume_async",
        )),
    )
    for method in methods
}

# Original class markers at ed9fa78ef7b2e550e94da3448cda13a9f84bd58f.
# These retired query methods had no additional method or module lane markers.
_QUERY_ORIGINAL_CLASS_MARKERS = {
    "tests/test_query.py": ("cosmosCircuitBreaker", "cosmosQuery", "cosmosAADQuery"),
    "tests/test_query_async.py": ("cosmosCircuitBreaker", "cosmosQuery", "cosmosAADQuery"),
    "tests/test_none_options.py": ("cosmosEmulator",),
    "tests/test_none_options_async.py": ("cosmosEmulator",),
    "tests/test_orderby.py": ("cosmosQuery", "cosmosAADLong"),
    "tests/test_query_feed_range.py": ("cosmosQuery", "cosmosAADSplit"),
    "tests/test_query_feed_range_async.py": ("cosmosQuery", "cosmosAADSplit"),
    "tests/test_query_feed_range_multipartition.py": ("cosmosQuery",),
    "tests/test_query_feed_range_multipartition_async.py": ("cosmosQuery", "cosmosAADQuery"),
}
RETIRED_QUERY_SOURCE_MARKERS = {
    reference: frozenset(_QUERY_ORIGINAL_CLASS_MARKERS[reference.split("::")[0]]) for reference in RETIRED_QUERY_SOURCES
}

RETIRED_CONNECTION_STRING_SOURCES = {
    "tests/test_utils.py::TestsUtils.test_connection_string": (
        "tests/from_connection_string/sync/test_from_connection_string.py"
        "::TestsUtils.test_connection_string_rust"
    ),
    "tests/test_item_body_serialization.py::TestClientOptionWiring.test_sync_connection_string_forwards_option": (
        "tests/from_connection_string/sync/test_from_connection_string.py"
        "::TestClientOptionWiring.test_sync_connection_string_forwards_option_rust"
    ),
    "tests/test_item_body_serialization.py::TestClientOptionWiring.test_async_connection_string_forwards_option": (
        "tests/from_connection_string/aio/test_from_connection_string.py"
        "::TestClientOptionWiring.test_async_connection_string_forwards_option_rust"
    ),
    (
        "tests/test_user_agent_overwrite_regression.py"
        "::TestUserAgentOverwriteRegression.test_overwrite_via_from_connection_string"
    ): (
        "tests/from_connection_string/sync/test_from_connection_string.py"
        "::TestUserAgentOverwriteRegression.test_overwrite_via_from_connection_string_rust"
    ),
    (
        "tests/test_user_agent_overwrite_regression_async.py"
        "::TestUserAgentOverwriteRegressionAsync.test_overwrite_via_from_connection_string_async"
    ): (
        "tests/from_connection_string/aio/test_from_connection_string.py"
        "::TestUserAgentOverwriteRegressionAsync.test_overwrite_via_from_connection_string_async_rust"
    ),
}

# Historical lanes at ed9fa78ef7b2e550e94da3448cda13a9f84bd58f for the other
# retirements. Each of these sources resolves to the copy itself, so the copy's
# own decorators cannot be used as the original lanes.
_OTHER_RETIRED_SOURCE_LANES = (
    (("cosmosLong",), (
        "tests/test_auto_scale.py::TestAutoScale.test_autoscale_create_container",
        "tests/test_auto_scale_async.py::TestAutoScaleAsync.test_autoscale_create_container_async",
        "tests/test_crud_container.py::TestCRUDContainerOperations.test_offer_read_and_query",
        "tests/test_crud_container.py::TestCRUDContainerOperations.test_offer_replace",
        "tests/test_crud_container.py::TestCRUDContainerOperations.test_replace_throughput_offer_with_int",
        "tests/test_crud_container.py::TestCRUDContainerOperations.test_replace_throughput_offer_with_object",
        "tests/test_crud_container.py::TestCRUDContainerOperations.test_negative_replace_throughput_with_all_configs_set",
    )),
    (("cosmosLong", "cosmosAADLong"), (
        "tests/test_container_properties_cache.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate",
        "tests/test_container_properties_cache.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate_sub_partition",
        "tests/test_container_properties_cache_async.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate_async",
        "tests/test_container_properties_cache_async.py::TestContainerPropertiesCache"
        ".test_offer_throughput_container_recreate_sub_partition_async",
        "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_offer_read_and_query_async",
        "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_offer_replace_async",
        "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_replace_throughput_offer_with_int",
        "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync.test_replace_throughput_offer_with_object",
        "tests/test_crud_container_async.py::TestCRUDContainerOperationsAsync"
        ".test_negative_replace_throughput_with_all_configs_set",
        "tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled"
        ".test_offer_read_and_query",
        "tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled"
        ".test_offer_replace",
        "tests/test_crud_response_payload_on_write_disabled_async.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_offer_read_and_query_async",
        "tests/test_crud_response_payload_on_write_disabled_async.py"
        "::TestCRUDOperationsAsyncResponsePayloadOnWriteDisabled.test_offer_replace_async",
    )),
    (("cosmosEmulator",), (
        "tests/test_backwards_compatibility.py::TestBackwardsCompatibility.test_offer_methods",
        *RETIRED_SESSION_TOKEN_SOURCES,
        "tests/test_utils.py::TestsUtils.test_connection_string",
        "tests/test_item_body_serialization.py::TestClientOptionWiring.test_sync_connection_string_forwards_option",
        "tests/test_item_body_serialization.py::TestClientOptionWiring.test_async_connection_string_forwards_option",
    )),
    (("cosmosEmulator", "cosmosAADLong"), (
        "tests/test_cosmos_responses.py::TestCosmosResponses.test_container_replace_throughput",
        "tests/test_cosmos_responses.py::TestCosmosResponses.test_database_replace_throughput",
        "tests/test_cosmos_responses_async.py::TestCosmosResponsesAsync.test_container_replace_throughput_async",
        "tests/test_cosmos_responses_async.py::TestCosmosResponsesAsync.test_database_replace_throughput_async",
        "tests/test_user_agent_overwrite_regression.py"
        "::TestUserAgentOverwriteRegression.test_overwrite_via_from_connection_string",
        "tests/test_user_agent_overwrite_regression_async.py"
        "::TestUserAgentOverwriteRegressionAsync.test_overwrite_via_from_connection_string_async",
    )),
)

_CHANGE_FEED_READ_TIMEOUT_SOURCES = {
    f"tests/test_read_timeout_propagation{suffix}.py::TestReadTimeoutPropagation{class_suffix}"
    f".test_per_call_read_timeout_propagates_to_change_feed{suffix}":
        "tests/query_items_change_feed/test_public_feed.py::test_change_feed_read_timeout_replacement_rust"
    for suffix, class_suffix in (("", ""), ("_async", "Async"))
}

#: Original lanes for every retired source that resolves to its own copy.
RETIRED_SOURCE_MARKERS = {
    **dict.fromkeys(_CHANGE_FEED_READ_TIMEOUT_SOURCES, frozenset({"cosmosEmulator", "cosmosAADQuery"})),
    **RETIRED_DATABASE_SOURCE_MARKERS,
    **RETIRED_QUERY_SOURCE_MARKERS,
    **{reference: frozenset(lanes) for lanes, references in _OTHER_RETIRED_SOURCE_LANES for reference in references},
}

RETIRED_TEST_SOURCES = {
    **_CHANGE_FEED_READ_TIMEOUT_SOURCES,
    **RETIRED_THROUGHPUT_SOURCES,
    **RETIRED_SESSION_TOKEN_SOURCES,
    **RETIRED_QUERY_SOURCES,
    **RETIRED_CONNECTION_STRING_SOURCES,
}

# Historical Source comments retain the original identifiers after name-only renames.
RENAMED_TEST_SOURCES = {
    "tests/test_query.py::TestQuery.test_full_pk_continuation_emits_legacy_by_default": (
        "tests/test_query.py::TestQuery.test_full_pk_continuation_emits_service_token_by_default"
    ),
    "tests/test_query.py::TestQuery.test_full_pk_legacy_replay_resumes_same_page": (
        "tests/test_query.py::TestQuery.test_full_pk_service_token_replay_resumes_same_page"
    ),
    "tests/test_query_async.py::TestQueryAsync.test_full_pk_continuation_emits_legacy_by_default_async": (
        "tests/test_query_async.py::TestQueryAsync.test_full_pk_continuation_emits_service_token_by_default_async"
    ),
    "tests/test_query_async.py::TestQueryAsync.test_full_pk_legacy_replay_resumes_same_page_async": (
        "tests/test_query_async.py::TestQueryAsync.test_full_pk_service_token_replay_resumes_same_page_async"
    ),
    "tests/test_query_feed_range_multipartition.py::TestFeedRangeMultiPartition.test_legacy_opaque_token_compat": (
        "tests/test_query_feed_range_multipartition.py::TestFeedRangeMultiPartition.test_service_token_compat"
    ),
    (
        "tests/test_query_feed_range_multipartition_async.py"
        "::TestFeedRangeMultiPartitionAsync.test_legacy_opaque_token_compat_async"
    ): (
        "tests/test_query_feed_range_multipartition_async.py"
        "::TestFeedRangeMultiPartitionAsync.test_service_token_compat_async"
    ),
}
RETIRED_TEST_SOURCES.update(RENAMED_TEST_SOURCES)
