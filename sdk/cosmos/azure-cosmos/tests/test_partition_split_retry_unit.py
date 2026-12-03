# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""
Sync unit tests for partition split (410) retry logic.
"""

import gc
import time
import unittest
from unittest.mock import patch, MagicMock

import pytest
from azure.core.exceptions import ServiceRequestError

from azure.cosmos import exceptions, PartitionKey
from azure.cosmos import _retry_utility
from azure.cosmos._cosmos_client_connection import CosmosClientConnection
from azure.cosmos._execution_context.base_execution_context import _DefaultQueryExecutionContext
from azure.cosmos._execution_context.execution_dispatcher import _ProxyQueryExecutionContext
from azure.cosmos._execution_context.query_execution_info import _PartitionedQueryExecutionInfo
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos._routing import routing_range
from azure.cosmos._routing.feed_range_continuation import (
    _FIELD_BACKEND_CONTINUATION,
    _FIELD_COLLECTION_RID,
    _FIELD_CONTINUATIONS,
    _FIELD_FEEDRANGE_HASH,
    _FIELD_QUERY_HASH,
    _FIELD_VERSION,
    _TOKEN_VERSION,
    _decode_token,
    _encode_token,
    _hash_feed_range,
    _hash_query_spec,
)
from azure.cosmos.http_constants import HttpHeaders, StatusCodes, SubStatusCodes

# tracemalloc is not available in PyPy, so we import conditionally
try:
    import tracemalloc
    HAS_TRACEMALLOC = True
except ImportError:
    HAS_TRACEMALLOC = False



class MockGlobalEndpointManager:
    """Mock global endpoint manager for testing."""
    def is_per_partition_automatic_failover_applicable(self, request):
        return False

    def is_circuit_breaker_applicable(self, request):
        return False


class _NoRetryPolicy:
    """Simple retry policy stub used to isolate Execute() 410 behavior in tests."""

    def __init__(self, *args, **kwargs):
        self.retry_after_in_milliseconds = 0

    def ShouldRetry(self, exception):
        return False


class _NoRetryResourceThrottlePolicy(_NoRetryPolicy):
    def __init__(self, *args, **kwargs):
        super(_NoRetryResourceThrottlePolicy, self).__init__(*args, **kwargs)
        self.current_retry_attempt_count = 0
        self.cumulative_wait_time_in_milliseconds = 0


class MockRoutingMapProvider:
    """Mock routing map provider with a collection routing map cache."""
    def __init__(self):
        self._collection_routing_map_by_item = {}


class MockClient:
    """Mock Cosmos client for testing partition split retry logic."""
    def __init__(self):
        self._global_endpoint_manager = MockGlobalEndpointManager()
        self._routing_map_provider = MockRoutingMapProvider()
        self.last_response_headers = {}
        self.refresh_routing_map_provider_call_count = 0
        self.last_refresh_collection_link = None
        self.last_refresh_previous_map = None

    def refresh_routing_map_provider(self, collection_link=None, previous_routing_map=None, feed_options=None):
        self.refresh_routing_map_provider_call_count += 1
        self.last_refresh_collection_link = collection_link
        self.last_refresh_previous_map = previous_routing_map

    def reset_counts(self):
        """Reset call counts for reuse in tests."""
        self.refresh_routing_map_provider_call_count = 0
        self.last_refresh_collection_link = None
        self.last_refresh_previous_map = None


def create_410_partition_split_error():
    """Create a 410 partition split error for testing."""
    error = exceptions.CosmosHttpResponseError(
        status_code=StatusCodes.GONE,
        message="Partition key range is gone"
    )
    error.sub_status = SubStatusCodes.PARTITION_KEY_RANGE_GONE
    return error


def raise_410_partition_split_error(*args, **kwargs):
    """Raise a 410 partition split error - for use as mock side_effect."""
    raise create_410_partition_split_error()



@pytest.mark.cosmosEmulator
class TestPartitionSplitRetryUnit(unittest.TestCase):
    """
    Sync unit tests for 410 partition split retry logic.
    """

    @staticmethod
    def _create_minimal_connection() -> CosmosClientConnection:
        client = CosmosClientConnection.__new__(CosmosClientConnection)
        client.default_headers = {}
        client.last_response_headers = {}
        client._UpdateSessionIfRequired = lambda *args, **kwargs: None
        client.availability_strategy = None
        client.availability_strategy_executor = None
        client.availability_strategy_max_concurrency = None
        return client

    def test_top_query_replaces_gone_range_in_request_headers(self):
        for ordered, continuation_split in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(ordered=ordered, continuation_split=continuation_split):
                client = self._create_minimal_connection()
                client.UseMultipleWriteLocations = False
                client.master_key = None
                client.resource_tokens = None
                client.client_id = None
                client.connection_policy = ConnectionPolicy()
                client._CosmosClientConnection__container_properties_cache = {}
                client._query_compatibility_mode = client._QueryCompatibilityMode.Default
                client._global_endpoint_manager = MagicMock()
                client._routing_map_provider = MagicMock()
                client.refresh_routing_map_provider = MagicMock()
                parent = {"id": "0", "minInclusive": "", "maxExclusive": "80"}
                children = [
                    {"id": "2", "minInclusive": "", "maxExclusive": "40"},
                    {"id": "3", "minInclusive": "40", "maxExclusive": "80"},
                ]
                stable = {"id": "1", "minInclusive": "80", "maxExclusive": "FF"}

                def overlapping(_link, ranges, _options):
                    targets = children + [stable] if client.refresh_routing_map_provider.called else [parent, stable]
                    return [
                        target
                        for target in targets
                        if any(target["minInclusive"] < r.max and r.min < target["maxExclusive"] for r in ranges)
                    ]

                client._routing_map_provider.get_overlapping_ranges.side_effect = overlapping
                seen_range_ids = []
                seen_continuations = []

                def post(_path, _params, _query, headers, **_kwargs):
                    range_id = headers.get(HttpHeaders.PartitionKeyRangeID)
                    seen_range_ids.append(range_id)
                    continuation = headers.get(HttpHeaders.Continuation)
                    seen_continuations.append(continuation)
                    response_headers = {}
                    if range_id == parent["id"]:
                        if not continuation_split or continuation:
                            raise create_410_partition_split_error()
                        rows = [{"id": "0"}]
                        response_headers[HttpHeaders.Continuation] = "after-0"
                    else:
                        rows = [{"id": {"2": "A", "3": "B", "1": "C"}[range_id]}]
                    if ordered:
                        rows = [{"payload": row, "orderByItems": [{"item": row["id"]}]} for row in rows]
                    return {"Documents": rows}, response_headers

                query = "SELECT TOP 2 c.id FROM c" + (" ORDER BY c.id" if ordered else "")
                info = _PartitionedQueryExecutionInfo(
                    {
                        "queryInfo": {"top": 2, "orderBy": ["Ascending"] if ordered else [], "distinctType": "None"},
                        "queryRanges": [{"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False}],
                    }
                )
                with patch.object(client, "_CosmosClientConnection__Post", side_effect=post), patch(
                    "azure.cosmos._cosmos_client_connection.base.set_session_token_header",
                ):
                    proxy = _ProxyQueryExecutionContext(client, "dbs/db/colls/c", query, {}, None, None, None, "docs")
                    pipeline = proxy._create_pipelined_execution_context(info)
                    expected = [{"id": "0"}, {"id": "A"}] if continuation_split else [{"id": "A"}, {"id": "B"}]
                    self.assertEqual(list(pipeline), expected)

                if continuation_split:
                    self.assertEqual(seen_range_ids, ["0", "1", "0", "2", "3"])
                    self.assertEqual(seen_continuations, [None, None, "after-0", "after-0", "after-0"])
                else:
                    self.assertEqual(seen_range_ids, ["0", "2", "3", "1"])
                client.refresh_routing_map_provider.assert_called_once()

    def test_queryfeed_internal_capture_uses_options_dict(self):
        """QueryFeed should honor _internal_response_headers_capture from options."""
        client = self._create_minimal_connection()
        captured_headers = {"stale": "value"}
        expected_headers = {HttpHeaders.Continuation: "checkpoint-token", "x-ms-request-charge": "1.0"}

        with patch('azure.cosmos._cosmos_client_connection.base.GetHeaders', return_value={}):
            with patch('azure.cosmos._cosmos_client_connection.base.set_session_token_header', return_value=None):
                with patch.object(
                    client,
                    '_CosmosClientConnection__Get',
                    return_value=({"Documents": [{"id": "doc1"}]}, expected_headers),
                ):
                    docs, response_headers = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query=None,
                        options={"_internal_response_headers_capture": captured_headers},
                    )

        self.assertEqual(docs, [{"id": "doc1"}])
        self.assertEqual(response_headers, expected_headers)
        self.assertEqual(captured_headers, expected_headers)

    def test_queryfeed_internal_capture_falls_back_to_kwargs(self):
        """QueryFeed should still support kwargs-based internal capture for compatibility."""
        client = self._create_minimal_connection()
        kwargs_capture = {"stale": "value"}
        expected_headers = {HttpHeaders.Continuation: "checkpoint-token-kwargs", "x-ms-request-charge": "1.0"}

        with patch('azure.cosmos._cosmos_client_connection.base.GetHeaders', return_value={}):
            with patch('azure.cosmos._cosmos_client_connection.base.set_session_token_header', return_value=None):
                with patch.object(
                    client,
                    '_CosmosClientConnection__Get',
                    return_value=({"Documents": [{"id": "doc2"}]}, expected_headers),
                ):
                    docs, response_headers = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query=None,
                        options={},
                        _internal_response_headers_capture=kwargs_capture,
                    )

        self.assertEqual(docs, [{"id": "doc2"}])
        self.assertEqual(response_headers, expected_headers)
        self.assertEqual(kwargs_capture, expected_headers)

    def test_queryfeed_internal_capture_both_present_populates_one(self):
        """When both options- and kwargs-based capture dicts are present
        (a configuration that does not occur in production — the two
        upstream paths are mutually exclusive by design), QueryFeed must
        populate exactly one of the two capture dicts with the response
        headers. Precedence is intentionally unspecified.
        """
        client = self._create_minimal_connection()
        options_capture: dict = {}
        kwargs_capture: dict = {}
        expected_headers = {HttpHeaders.Continuation: "checkpoint-token-both", "x-ms-request-charge": "1.0"}

        with patch('azure.cosmos._cosmos_client_connection.base.GetHeaders', return_value={}):
            with patch('azure.cosmos._cosmos_client_connection.base.set_session_token_header', return_value=None):
                with patch.object(
                    client,
                    '_CosmosClientConnection__Get',
                    return_value=({"Documents": [{"id": "doc3"}]}, expected_headers),
                ):
                    docs, response_headers = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query=None,
                        options={"_internal_response_headers_capture": options_capture},
                        _internal_response_headers_capture=kwargs_capture,
                    )

        self.assertEqual(docs, [{"id": "doc3"}])
        self.assertEqual(response_headers, expected_headers)
        populated = [d for d in (options_capture, kwargs_capture) if d == expected_headers]
        self.assertEqual(
            len(populated), 1,
            f"expected exactly one capture dict populated; got options={options_capture!r}, kwargs={kwargs_capture!r}",
        )

    def test_execution_context_state_reset_on_partition_split(self):
        """
        Test that execution context state is properly reset on 410 partition split retry.
        Verifies the fix where the while loop in _fetch_items_helper_no_retries
        would not execute after a retry because _has_started was still True.
        """
        mock_client = MockClient()

        def mock_fetch_function(options):
            return ([{"id": "1"}], {})

        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)

        # simulate state after first successful fetch but before 410 error
        context._has_started = True
        context._continuation = None

        # Verify the loop condition without state reset - this is false
        loop_condition_without_reset = context._continuation or not context._has_started
        assert not loop_condition_without_reset, \
            "Without state reset, loop condition should be False"

        # Verify _fetch_items_helper_no_retries returns empty when state is not reset
        fetch_was_called = [False]

        def tracking_fetch(options):
            fetch_was_called[0] = True
            return ([{"id": "1"}], {})

        result = context._fetch_items_helper_no_retries(tracking_fetch)
        assert not fetch_was_called[0], \
            "Fetch should NOT be called when _has_started=True and _continuation=None"
        assert result == [], \
            "Should return empty list when while loop doesn't execute"

        # Now reset state
        context._has_started = False
        context._continuation = None

        # verify the loop condition with state reset
        loop_condition_with_reset = context._continuation or not context._has_started
        assert loop_condition_with_reset, \
            "With state reset, loop condition should be True"

        # verify _fetch_items_helper_no_retries works after state reset
        result = context._fetch_items_helper_no_retries(tracking_fetch)
        assert fetch_was_called[0], \
            "Fetch SHOULD be called after state reset"
        assert result == [{"id": "1"}], \
            "Should return documents after state reset"

    def test_execution_context_reattaches_internal_capture_each_loop_iteration(self):
        """`_fetch_items_helper_no_retries` must reattach capture dict every iteration.

        `__QueryFeed` pops `_internal_response_headers_capture` from options, so
        the execution-context loop must set it back before each fetch call.
        This test drives the empty-page-with-continuation path (two iterations)
        and asserts both iterations receive the same capture dict object.
        """
        mock_client = MockClient()
        context = _DefaultQueryExecutionContext(mock_client, {}, lambda _opts: ([], {}))

        seen_capture_presence = []
        fetch_call_count = [0]

        def mock_fetch_function(options):
            fetch_call_count[0] += 1
            capture = options.pop("_internal_response_headers_capture", None)
            seen_capture_presence.append(capture is context._internal_response_headers_capture)
            if fetch_call_count[0] == 1:
                # Force a second loop iteration (empty page + continuation).
                return ([], {HttpHeaders.Continuation: "token-for-second-iteration"})
            return ([{"id": "doc-final"}], {})

        result = context._fetch_items_helper_no_retries(mock_fetch_function)

        assert fetch_call_count[0] == 2, "Expected two fetch iterations"
        assert seen_capture_presence == [True, True], (
            "Capture dict must be attached on every iteration, not just the first"
        )
        assert result == [{"id": "doc-final"}]

    @patch('azure.cosmos._retry_utility.Execute')
    def test_retry_with_410_resets_state_and_succeeds(self, mock_execute):
        """
        Test the full retry flow: 410 partition split error triggers state reset and retry succeeds.
        """
        mock_client = MockClient()
        expected_docs = [{"id": "success"}]
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise create_410_partition_split_error()
            return expected_docs

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            return (expected_docs, {})

        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert call_count[0] == 2, "Should have retried once after 410"
        assert mock_client.refresh_routing_map_provider_call_count == 1, \
            "refresh_routing_map_provider should be called once on 410"
        assert result == expected_docs, "Should return expected documents after retry"

    @patch('azure.cosmos._retry_utility.Execute')
    def test_retry_with_410_uses_checkpoint_continuation_from_internal_capture(self, mock_execute):
        """410 retry should resume from checkpoint continuation stamped by __QueryFeed."""
        mock_client = MockClient()
        expected_docs = [{"id": "success"}]
        seen_continuations = []
        call_count = [0]
        context = _DefaultQueryExecutionContext(mock_client, {}, lambda _options: (expected_docs, {}))

        def execute_side_effect(client, _global_endpoint_manager, callback, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                context._internal_response_headers_capture[HttpHeaders.Continuation] = "checkpoint-token"
                raise create_410_partition_split_error()
            return callback()

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            seen_continuations.append(options.get("continuation"))
            return (expected_docs, {})

        context._fetch_function = mock_fetch_function
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert call_count[0] == 2
        assert seen_continuations == ["checkpoint-token"]
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility.Execute')
    def test_retry_with_410_uses_queryfeed_captured_checkpoint_end_to_end(self, mock_execute):
        """End-to-end: QueryFeed stamps capture dict, 410 occurs, retry resumes from checkpoint token."""
        mock_client = MockClient()
        query_client = self._create_minimal_connection()
        query_client._query_compatibility_mode = query_client._QueryCompatibilityMode.Default

        context = None
        seen_continuations = []
        execute_call_count = [0]

        def post_side_effect(_path, _request_params, _query, req_headers, **_kwargs):
            continuation = req_headers.get(HttpHeaders.Continuation)
            if continuation:
                return ({"Documents": [{"id": "resumed"}]}, {})
            return ({"Documents": [{"id": "checkpoint-page"}]}, {HttpHeaders.Continuation: "checkpoint-token"})

        def execute_side_effect(_client, _global_endpoint_manager, callback, **kwargs):
            execute_call_count[0] += 1
            if execute_call_count[0] == 1:
                callback()
                raise create_410_partition_split_error()
            return callback()

        mock_execute.side_effect = execute_side_effect

        def fetch_function(options):
            seen_continuations.append(options.get("continuation"))
            docs, headers = query_client.QueryFeed(
                path="/dbs/db/colls/c1/docs",
                collection_id="rid-c1",
                query="SELECT * FROM c",
                options=options,
            )
            return docs, headers

        def mock_get_headers(*args, **kwargs):
            options = args[7] if len(args) > 7 else kwargs.get("options", {})
            headers = {}
            if options and options.get("continuation") is not None:
                headers[HttpHeaders.Continuation] = options.get("continuation")
            return headers

        context = _DefaultQueryExecutionContext(mock_client, {}, fetch_function)

        with patch('azure.cosmos._cosmos_client_connection.base.GetHeaders', side_effect=mock_get_headers):
            with patch('azure.cosmos._cosmos_client_connection.base.set_session_token_header', return_value=None):
                with patch.object(query_client, '_CosmosClientConnection__Post', side_effect=post_side_effect):
                    result = context._fetch_items_helper_with_retries(fetch_function)

        assert execute_call_count[0] == 2
        assert seen_continuations == [None, "checkpoint-token"]
        assert result == [{"id": "resumed"}]

    @patch('azure.cosmos._retry_utility.Execute')
    def test_retry_with_410_ignores_stale_shared_client_headers(self, mock_execute):
        """Retry resumes from request-local captured headers, not shared client headers."""
        mock_client = MockClient()
        mock_client.last_response_headers = {HttpHeaders.Continuation: "stale-global-token"}
        expected_docs = [{"id": "success"}]
        seen_continuations = []
        call_count = [0]
        context = _DefaultQueryExecutionContext(mock_client, {}, lambda _options: (expected_docs, {}))

        def execute_side_effect(_client, _global_endpoint_manager, callback, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                context._internal_response_headers_capture[HttpHeaders.Continuation] = "fresh-checkpoint"
                raise create_410_partition_split_error()
            return callback()

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            seen_continuations.append(options.get("continuation"))
            return (expected_docs, {})

        context._fetch_function = mock_fetch_function
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert call_count[0] == 2
        assert seen_continuations == ["fresh-checkpoint"]
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility.Execute')
    def test_retry_with_410_without_checkpoint_continuation_retries_from_none(self, mock_execute):
        """If no checkpoint header is stamped, continuation should remain None on retry."""
        mock_client = MockClient()
        expected_docs = [{"id": "success"}]
        seen_continuations = []
        call_count = [0]

        def execute_side_effect(client, _global_endpoint_manager, callback, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                context._internal_response_headers_capture.clear()
                raise create_410_partition_split_error()
            return callback()

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            seen_continuations.append(options.get("continuation"))
            return (expected_docs, {})

        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert call_count[0] == 2
        assert seen_continuations == [None]
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility.Execute')
    def test_retry_with_multiple_410_uses_latest_checkpoint_continuation(self, mock_execute):
        """Across repeated 410 retries, execution should resume using the latest checkpoint token."""
        mock_client = MockClient()
        expected_docs = [{"id": "success"}]
        seen_continuations = []
        call_count = [0]

        def execute_side_effect(client, _global_endpoint_manager, callback, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                context._internal_response_headers_capture[HttpHeaders.Continuation] = "checkpoint-token-1"
                raise create_410_partition_split_error()
            if call_count[0] == 2:
                context._internal_response_headers_capture[HttpHeaders.Continuation] = "checkpoint-token-2"
                raise create_410_partition_split_error()
            return callback()

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            seen_continuations.append(options.get("continuation"))
            return (expected_docs, {})

        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert call_count[0] == 3
        assert seen_continuations == ["checkpoint-token-2"]
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility.Execute')
    def test_mid_pagination_split_retries_from_checkpoint_without_duplicates(self, mock_execute):
        """Simulate page2 split and verify retry resumes from checkpoint token, not from page1."""
        mock_client = MockClient()

        docs_page_1 = [{"id": "1"}, {"id": "2"}, {"id": "3"}, {"id": "4"}, {"id": "5"}]
        docs_page_2 = [{"id": "6"}, {"id": "7"}, {"id": "8"}, {"id": "9"}, {"id": "10"}]

        def execute_side_effect(client, _global_endpoint_manager, callback, **kwargs):
            return callback()

        mock_execute.side_effect = execute_side_effect

        fetch_calls = []

        def mock_fetch_function(options):
            continuation = options.get("continuation")
            fetch_calls.append(continuation)

            if continuation is None:
                return (docs_page_1, {HttpHeaders.Continuation: "token-after-page-1"})

            if continuation == "token-after-page-1":
                # Simulate __QueryFeed writing a checkpoint before re-raising split error.
                context._internal_response_headers_capture[HttpHeaders.Continuation] = "checkpoint-after-split"
                raise create_410_partition_split_error()

            if continuation == "checkpoint-after-split":
                return (docs_page_2, {})

            self.fail(f"Unexpected continuation seen by fetch: {continuation}")

        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)

        first_result = context._fetch_items_helper_with_retries(mock_fetch_function)
        self.assertListEqual(first_result, docs_page_1)

        second_result = context._fetch_items_helper_with_retries(mock_fetch_function)
        self.assertListEqual(second_result, docs_page_2)

        # Validate the second page did not replay page-1 items and resumed from checkpoint.
        self.assertEqual(fetch_calls, [None, "token-after-page-1", "checkpoint-after-split"])

    @patch('azure.cosmos._retry_utility.Execute')
    def test_pk_range_query_skips_410_retry_to_prevent_recursion(self, mock_execute):
        """
        Test that partition key range queries (marked with _internal_pk_range_fetch=True)
        skip the 410 partition split retry logic to prevent infinite recursion.

        When a 410 partition split error occurs:
        1. SDK calls refresh_routing_map_provider() which clears the routing map cache
        2. SDK retries the query
        3. Retry needs partition key ranges, which triggers _ReadPartitionKeyRanges
        4. If _ReadPartitionKeyRanges also uses 410 retry logic and gets a 410,
           it would call refresh_routing_map_provider() again, creating infinite recursion

        This test verifies that queries with _internal_pk_range_fetch=True do not
        trigger the 410 retry with refresh logic.
        """
        mock_client = MockClient()
        options = {"_internal_pk_range_fetch": True}

        mock_execute.side_effect = raise_410_partition_split_error

        def mock_fetch_function(options):
            return ([{"id": "1"}], {})

        context = _DefaultQueryExecutionContext(mock_client, options, mock_fetch_function)

        with pytest.raises(exceptions.CosmosHttpResponseError) as exc_info:
            context._fetch_items_helper_with_retries(mock_fetch_function)

        assert exc_info.value.status_code == StatusCodes.GONE
        assert mock_client.refresh_routing_map_provider_call_count == 0, \
            "refresh_routing_map_provider should NOT be called for PK range queries"
        assert mock_execute.call_count == 1, \
            "Execute should only be called once - no retry for PK range queries"

    @patch('azure.cosmos._retry_utility.Execute')
    def test_410_retry_behavior_with_and_without_pk_range_flag(self, mock_execute):
        """
        Test that verifies the fix for the partition split recursion problem.

        The fix ensures:
        - Regular queries retry up to 3 times on 410, calling refresh each time
        - PK range queries (with _internal_pk_range_fetch flag) skip retry entirely,
          preventing infinite recursion when refresh_routing_map_provider triggers
          another PK range query that also gets a 410
        """
        mock_client = MockClient()

        mock_execute.side_effect = raise_410_partition_split_error

        def mock_fetch_function(options):
            return ([{"id": "1"}], {})

        # Test 1: Regular query (no flag) - should retry 3 times
        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)

        with pytest.raises(exceptions.CosmosHttpResponseError):
            context._fetch_items_helper_with_retries(mock_fetch_function)

        assert mock_client.refresh_routing_map_provider_call_count == 3, \
            f"Expected 3 refresh calls, got {mock_client.refresh_routing_map_provider_call_count}"
        assert mock_execute.call_count == 4, \
            f"Expected 4 Execute calls, got {mock_execute.call_count}"

        # Test 2: PK range query (with flag) - should NOT retry
        mock_client.reset_counts()
        mock_execute.reset_mock()
        mock_execute.side_effect = raise_410_partition_split_error

        options_with_flag = {"_internal_pk_range_fetch": True}
        context_pk_range = _DefaultQueryExecutionContext(mock_client, options_with_flag, mock_fetch_function)

        with pytest.raises(exceptions.CosmosHttpResponseError):
            context_pk_range._fetch_items_helper_with_retries(mock_fetch_function)

        assert mock_client.refresh_routing_map_provider_call_count == 0, \
            f"With flag, expected 0 refresh calls, got {mock_client.refresh_routing_map_provider_call_count}"
        assert mock_execute.call_count == 1, \
            f"With flag, expected 1 Execute call, got {mock_execute.call_count}"

    @pytest.mark.skipif(not HAS_TRACEMALLOC, reason="tracemalloc not available in PyPy")
    @patch('azure.cosmos._retry_utility.Execute')
    def test_memory_bounded_no_leak_on_410_retries(self, mock_execute):
        """
        Test that memory usage is bounded during 410 partition split retries.
        - Execute calls are bounded (max 4: 1 initial + 3 retries)
        - Refresh calls are bounded (max 3)
        - Memory growth is minimal (no recursive accumulation)
        - No infinite recursion (max depth = 0 for PK range queries)
        """
        tracemalloc.start()
        gc.collect()
        snapshot_before = tracemalloc.take_snapshot()
        start_time = time.time()

        mock_client = MockClient()

        mock_execute.side_effect = raise_410_partition_split_error

        def mock_fetch_function(options):
            return ([{"id": "1"}], {})

        # Test regular query - should have bounded retries
        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)

        with pytest.raises(exceptions.CosmosHttpResponseError):
            context._fetch_items_helper_with_retries(mock_fetch_function)

        elapsed_time = time.time() - start_time
        gc.collect()
        snapshot_after = tracemalloc.take_snapshot()
        top_stats = snapshot_after.compare_to(snapshot_before, 'lineno')
        memory_growth = sum(stat.size_diff for stat in top_stats if stat.size_diff > 0)
        peak_memory = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()

        # Collect metrics
        execute_calls = mock_execute.call_count
        refresh_calls = mock_client.refresh_routing_map_provider_call_count


        assert execute_calls == 4, \
            f"Execute calls should be bounded to 4, got {execute_calls}"
        assert refresh_calls == 3, \
            f"Refresh calls should be bounded to 3, got {refresh_calls}"
        assert elapsed_time < 1.0, \
            f"Should complete quickly (< 1s), took {elapsed_time:.2f}s - indicates no infinite loop"
        assert memory_growth < 500 * 1024, \
            f"Memory growth should be < 500KB, got {memory_growth / 1024:.2f} KB - indicates no memory leak"

        # Test PK range query - should have NO retries (prevents recursion)
        mock_client.reset_counts()
        mock_execute.reset_mock()
        mock_execute.side_effect = raise_410_partition_split_error

        options_with_flag = {"_internal_pk_range_fetch": True}
        context_pk = _DefaultQueryExecutionContext(mock_client, options_with_flag, mock_fetch_function)

        with pytest.raises(exceptions.CosmosHttpResponseError):
            context_pk._fetch_items_helper_with_retries(mock_fetch_function)

        pk_execute_calls = mock_execute.call_count
        pk_refresh_calls = mock_client.refresh_routing_map_provider_call_count


        assert pk_execute_calls == 1, \
            f"PK range query should have 1 execute call, got {pk_execute_calls}"
        assert pk_refresh_calls == 0, \
            f"PK range query should have 0 refresh calls, got {pk_refresh_calls}"

    @patch('azure.cosmos._retry_utility.Execute')
    def test_targeted_refresh_with_resource_link(self, mock_execute):
        """
        Test that when resource_link is provided and a cached routing map exists,
        the 410 retry uses targeted refresh (passing collection_link and previous_map)
        instead of the global refresh.
        """
        mock_client = MockClient()
        # Simulate a cached routing map for this collection
        fake_routing_map = {"etag": "fake-etag", "ranges": ["range1"]}
        mock_client._routing_map_provider._collection_routing_map_by_item[
            "dbs/testdb/colls/testcoll"
        ] = fake_routing_map

        expected_docs = [{"id": "success"}]
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise create_410_partition_split_error()
            return expected_docs

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            return (expected_docs, {})

        resource_link = "dbs/testdb/colls/testcoll"
        context = _DefaultQueryExecutionContext(
            mock_client, {}, mock_fetch_function, resource_link=resource_link
        )
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert call_count[0] == 2, "Should have retried once after 410"
        assert mock_client.refresh_routing_map_provider_call_count == 1
        # Verify targeted refresh was used (collection_link and previous_map passed)
        assert mock_client.last_refresh_collection_link == resource_link, \
            "Should pass collection_link for targeted refresh"
        assert mock_client.last_refresh_previous_map == fake_routing_map, \
            "Should pass previous routing map for targeted refresh"
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility.Execute')
    def test_targeted_refresh_normalizes_resource_link_for_cache_lookup(self, mock_execute):
        """
        Test that previous-routing-map lookup normalizes resource links before
        cache lookup so slash-variant links still use incremental refresh.
        """
        mock_client = MockClient()
        fake_routing_map = {"etag": "fake-etag", "ranges": ["range1"]}
        mock_client._routing_map_provider._collection_routing_map_by_item[
            "dbs/testdb/colls/testcoll"
        ] = fake_routing_map

        expected_docs = [{"id": "success"}]
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise create_410_partition_split_error()
            return expected_docs

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            return (expected_docs, {})

        resource_link = "/dbs/testdb/colls/testcoll/"
        context = _DefaultQueryExecutionContext(
            mock_client, {}, mock_fetch_function, resource_link=resource_link
        )
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert call_count[0] == 2, "Should have retried once after 410"
        assert mock_client.refresh_routing_map_provider_call_count == 1
        assert mock_client.last_refresh_collection_link == resource_link, \
            "Should pass collection_link for targeted refresh"
        assert mock_client.last_refresh_previous_map == fake_routing_map, \
            "Should normalize slash-variant resource link for cache lookup"
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility.Execute')
    def test_global_refresh_fallback_without_resource_link(self, mock_execute):
        """
        Test that when no resource_link is provided, the 410 retry falls back
        to the global refresh (no arguments to refresh_routing_map_provider).
        """
        mock_client = MockClient()
        expected_docs = [{"id": "success"}]
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise create_410_partition_split_error()
            return expected_docs

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            return (expected_docs, {})

        # No resource_link — should use global refresh
        context = _DefaultQueryExecutionContext(mock_client, {}, mock_fetch_function)
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert mock_client.refresh_routing_map_provider_call_count == 1
        assert mock_client.last_refresh_collection_link is None, \
            "Should NOT pass collection_link when resource_link is not set"
        assert mock_client.last_refresh_previous_map is None, \
            "Should NOT pass previous_map when resource_link is not set"
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility.Execute')
    def test_targeted_repopulation_when_no_cached_map(self, mock_execute):
        """
        Test that when resource_link is provided but there's no cached routing map
        for that collection, the 410 retry still refreshes only that collection.
        """
        mock_client = MockClient()
        expected_docs = [{"id": "success"}]
        call_count = [0]

        def execute_side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise create_410_partition_split_error()
            return expected_docs

        mock_execute.side_effect = execute_side_effect

        def mock_fetch_function(options):
            return (expected_docs, {})

        # resource_link provided but no cached map for it
        resource_link = "dbs/testdb/colls/testcoll"
        context = _DefaultQueryExecutionContext(
            mock_client, {}, mock_fetch_function, resource_link=resource_link
        )
        result = context._fetch_items_helper_with_retries(mock_fetch_function)

        assert mock_client.refresh_routing_map_provider_call_count == 1
        assert mock_client.last_refresh_collection_link == resource_link, \
            "Should target collection repopulation when no cached map exists"
        assert mock_client.last_refresh_previous_map is None, \
            "No cached map should pass previous_map=None"
        assert result == expected_docs

    @patch('azure.cosmos._retry_utility._container_recreate_retry_policy.ContainerRecreateRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_unavailable_retry_policy._ServiceUnavailableRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_request_retry_policy.ServiceRequestRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_response_retry_policy.ServiceResponseRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._timeout_failover_retry_policy._TimeoutFailoverRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._session_retry_policy._SessionRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._default_retry_policy.DefaultRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._resource_throttle_retry_policy.ResourceThrottleRetryPolicy', _NoRetryResourceThrottlePolicy)
    @patch('azure.cosmos._retry_utility._health_check_retry_policy.HealthCheckRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._endpoint_discovery_retry_policy.EndpointDiscoveryRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._gone_retry_policy.PartitionKeyRangeGoneRetryPolicy')
    def test_execute_410_path_uses_targeted_refresh_from_policy_context(self, mock_gone_policy):
        """Execute() should call targeted refresh when gone-policy context includes collection and routing map."""
        mock_client = MagicMock()
        mock_client.connection_policy = MagicMock()
        mock_client.connection_policy.RetryOptions = MagicMock(
            MaxRetryAttemptCount=0,
            FixedRetryIntervalInMilliseconds=0,
            MaxWaitTimeInSeconds=0,
        )
        mock_client.connection_policy.EnableEndpointDiscovery = False
        mock_client.last_response_headers = {}
        mock_client._container_properties_cache = {}
        mock_client._enable_diagnostics_logging = False
        mock_client.session = None
        mock_client._UpdateSessionIfRequired = MagicMock()
        mock_client.refresh_routing_map_provider = MagicMock()

        request_obj = MagicMock()
        request_obj.should_clear_session_token_on_session_read_failure = False
        request_obj.headers = {HttpHeaders.IntendedCollectionRID: "rid1"}

        request = MagicMock()
        request.headers = {HttpHeaders.IntendedCollectionRID: "rid1"}

        targeted_collection = "dbs/db1/colls/coll1"
        previous_map = {"etag": "etag-1"}
        feed_options = {"x-ms-documentdb-collection-rid": "rid1"}

        gone_policy = mock_gone_policy.return_value
        gone_policy.pop_refresh_context.return_value = (targeted_collection, previous_map, feed_options)
        gone_policy.ShouldRetry.return_value = False
        gone_policy.retry_after_in_milliseconds = 0

        def always_410(*args, **kwargs):
            raise create_410_partition_split_error()

        with pytest.raises(exceptions.CosmosHttpResponseError) as exc_info:
            _retry_utility.Execute(
                mock_client,
                MockGlobalEndpointManager(),
                always_410,
                request_obj,
                None,
                None,
                request,
            )

        assert exc_info.value.status_code == StatusCodes.GONE
        mock_client.refresh_routing_map_provider.assert_called_once_with(
            targeted_collection,
            previous_map,
            feed_options,
        )
        gone_policy.pop_refresh_context.assert_called_once()

    @patch('azure.cosmos._retry_utility._container_recreate_retry_policy.ContainerRecreateRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_unavailable_retry_policy._ServiceUnavailableRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_request_retry_policy.ServiceRequestRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_response_retry_policy.ServiceResponseRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._timeout_failover_retry_policy._TimeoutFailoverRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._session_retry_policy._SessionRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._default_retry_policy.DefaultRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._resource_throttle_retry_policy.ResourceThrottleRetryPolicy', _NoRetryResourceThrottlePolicy)
    @patch('azure.cosmos._retry_utility._health_check_retry_policy.HealthCheckRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._endpoint_discovery_retry_policy.EndpointDiscoveryRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._gone_retry_policy.PartitionKeyRangeGoneRetryPolicy')
    def test_execute_410_path_skips_refresh_when_context_missing_and_no_request_args(self, mock_gone_policy):
        """Execute() should skip refresh when 410 context is missing in callback/no-request path."""
        mock_client = MagicMock()
        mock_client.connection_policy = MagicMock()
        mock_client.connection_policy.RetryOptions = MagicMock(
            MaxRetryAttemptCount=0,
            FixedRetryIntervalInMilliseconds=0,
            MaxWaitTimeInSeconds=0,
        )
        mock_client.connection_policy.EnableEndpointDiscovery = False
        mock_client.last_response_headers = {}
        mock_client._container_properties_cache = {}
        mock_client._enable_diagnostics_logging = False
        mock_client.session = None
        mock_client._UpdateSessionIfRequired = MagicMock()
        mock_client.refresh_routing_map_provider = MagicMock()

        gone_policy = mock_gone_policy.return_value
        gone_policy.pop_refresh_context.return_value = (None, None, None)
        gone_policy.ShouldRetry.return_value = False
        gone_policy.retry_after_in_milliseconds = 0

        def always_410(*args, **kwargs):
            raise create_410_partition_split_error()

        with pytest.raises(exceptions.CosmosHttpResponseError) as exc_info:
            _retry_utility.Execute(
                mock_client,
                MockGlobalEndpointManager(),
                always_410,
            )

        assert exc_info.value.status_code == StatusCodes.GONE
        mock_client.refresh_routing_map_provider.assert_not_called()
        gone_policy.pop_refresh_context.assert_called_once()

    @patch('azure.cosmos._retry_utility._container_recreate_retry_policy.ContainerRecreateRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_unavailable_retry_policy._ServiceUnavailableRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_request_retry_policy.ServiceRequestRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_response_retry_policy.ServiceResponseRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._timeout_failover_retry_policy._TimeoutFailoverRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._session_retry_policy._SessionRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._default_retry_policy.DefaultRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._resource_throttle_retry_policy.ResourceThrottleRetryPolicy', _NoRetryResourceThrottlePolicy)
    @patch('azure.cosmos._retry_utility._health_check_retry_policy.HealthCheckRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._endpoint_discovery_retry_policy.EndpointDiscoveryRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._gone_retry_policy.PartitionKeyRangeGoneRetryPolicy')
    def test_execute_410_path_falls_back_to_global_refresh_when_context_missing(self, mock_gone_policy):
        """Execute() should call global refresh when gone-policy returns missing context."""
        mock_client = MagicMock()
        mock_client.connection_policy = MagicMock()
        mock_client.connection_policy.RetryOptions = MagicMock(
            MaxRetryAttemptCount=0,
            FixedRetryIntervalInMilliseconds=0,
            MaxWaitTimeInSeconds=0,
        )
        mock_client.connection_policy.EnableEndpointDiscovery = False
        mock_client.last_response_headers = {}
        mock_client._container_properties_cache = {}
        mock_client._enable_diagnostics_logging = False
        mock_client.session = None
        mock_client._UpdateSessionIfRequired = MagicMock()
        mock_client.refresh_routing_map_provider = MagicMock()

        request_obj = MagicMock()
        request_obj.should_clear_session_token_on_session_read_failure = False
        request_obj.headers = {}

        request = MagicMock()
        request.headers = {}

        gone_policy = mock_gone_policy.return_value
        gone_policy.pop_refresh_context.return_value = (None, None, None)
        gone_policy.ShouldRetry.return_value = False
        gone_policy.retry_after_in_milliseconds = 0

        def always_410(*args, **kwargs):
            raise create_410_partition_split_error()

        with pytest.raises(exceptions.CosmosHttpResponseError) as exc_info:
            _retry_utility.Execute(
                mock_client,
                MockGlobalEndpointManager(),
                always_410,
                request_obj,
                None,
                None,
                request,
            )

        assert exc_info.value.status_code == StatusCodes.GONE
        mock_client.refresh_routing_map_provider.assert_called_once_with()
        gone_policy.pop_refresh_context.assert_called_once()

    @patch('azure.cosmos._cosmos_client_connection.routing_map_provider.SmartRoutingMapProvider')
    def test_refresh_routing_map_provider_collection_scoped_repopulation_without_previous_map(self, mock_provider_ctor):
        """Collection link without previous map should still trigger targeted repopulation."""
        conn = object.__new__(CosmosClientConnection)
        conn._routing_map_provider = MagicMock()

        conn.refresh_routing_map_provider(
            collection_link="dbs/db/colls/c1",
            previous_routing_map=None,
            feed_options={}
        )

        conn._routing_map_provider.get_routing_map.assert_called_once_with(
            "dbs/db/colls/c1",
            feed_options={},
            force_refresh=True,
            previous_routing_map=None,
        )
        mock_provider_ctor.assert_not_called()

    def test_refresh_routing_map_provider_transient_targeted_error_falls_back_to_full(self):
        """Targeted refresh should degrade to full refresh (clear_cache) on transient transport errors."""
        conn = object.__new__(CosmosClientConnection)
        conn._routing_map_provider = MagicMock()
        conn._routing_map_provider.get_routing_map.side_effect = ServiceRequestError("network down")

        conn.refresh_routing_map_provider(
            collection_link="dbs/db/colls/c1",
            previous_routing_map=object(),
            feed_options={}
        )

        conn._routing_map_provider.clear_cache.assert_called_once()

    def test_refresh_routing_map_provider_410_targeted_error_falls_back_to_full(self):
        """Targeted refresh should treat 410 as transient and fall back to full refresh (clear_cache) with warning."""
        conn = object.__new__(CosmosClientConnection)
        conn._routing_map_provider = MagicMock()
        conn._routing_map_provider.get_routing_map.side_effect = exceptions.CosmosHttpResponseError(
            status_code=StatusCodes.GONE,
            message="partition split while refreshing routing map"
        )

        with self.assertLogs("azure.cosmos._cosmos_client_connection", level="WARNING") as logs:
            conn.refresh_routing_map_provider(
                collection_link="dbs/db/colls/c1",
                previous_routing_map=object(),
                feed_options={}
            )

        conn._routing_map_provider.clear_cache.assert_called_once()
        self.assertTrue(any("transient status code 410" in message for message in logs.output))

    @patch('azure.cosmos._cosmos_client_connection.routing_map_provider.SmartRoutingMapProvider')
    def test_refresh_routing_map_provider_non_transient_targeted_error_re_raises(self, mock_provider_ctor):
        """Targeted refresh should surface non-transient errors instead of masking them."""
        conn = object.__new__(CosmosClientConnection)
        conn._routing_map_provider = MagicMock()
        conn._routing_map_provider.get_routing_map.side_effect = exceptions.CosmosHttpResponseError(
            status_code=StatusCodes.BAD_REQUEST,
            message="bad request"
        )

        with self.assertRaises(exceptions.CosmosHttpResponseError):
            conn.refresh_routing_map_provider(
                collection_link="dbs/db/colls/c1",
                previous_routing_map=object(),
                feed_options={}
            )

        mock_provider_ctor.assert_not_called()

    @patch('azure.cosmos._retry_utility._container_recreate_retry_policy.ContainerRecreateRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_unavailable_retry_policy._ServiceUnavailableRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_request_retry_policy.ServiceRequestRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._service_response_retry_policy.ServiceResponseRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._timeout_failover_retry_policy._TimeoutFailoverRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._session_retry_policy._SessionRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._default_retry_policy.DefaultRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._resource_throttle_retry_policy.ResourceThrottleRetryPolicy', _NoRetryResourceThrottlePolicy)
    @patch('azure.cosmos._retry_utility._health_check_retry_policy.HealthCheckRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._endpoint_discovery_retry_policy.EndpointDiscoveryRetryPolicy', _NoRetryPolicy)
    @patch('azure.cosmos._retry_utility._gone_retry_policy.PartitionKeyRangeGoneRetryPolicy')
    def test_execute_410_path_uses_targeted_refresh_when_collection_link_exists_without_previous_map(self, mock_gone_policy):
        """Execute() should still do targeted refresh when collection link exists and previous map is None."""
        mock_client = MagicMock()
        mock_client.connection_policy = MagicMock()
        mock_client.connection_policy.RetryOptions = MagicMock(
            MaxRetryAttemptCount=0,
            FixedRetryIntervalInMilliseconds=0,
            MaxWaitTimeInSeconds=0,
        )
        mock_client.connection_policy.EnableEndpointDiscovery = False
        mock_client.last_response_headers = {}
        mock_client._container_properties_cache = {}
        mock_client._enable_diagnostics_logging = False
        mock_client.session = None
        mock_client._UpdateSessionIfRequired = MagicMock()
        mock_client.refresh_routing_map_provider = MagicMock()

        request_obj = MagicMock()
        request_obj.should_clear_session_token_on_session_read_failure = False
        request_obj.headers = {HttpHeaders.IntendedCollectionRID: "rid1"}

        request = MagicMock()
        request.headers = {HttpHeaders.IntendedCollectionRID: "rid1"}

        targeted_collection = "dbs/db1/colls/coll1"
        feed_options = {"x-ms-documentdb-collection-rid": "rid1"}

        gone_policy = mock_gone_policy.return_value
        gone_policy.pop_refresh_context.return_value = (targeted_collection, None, feed_options)
        gone_policy.ShouldRetry.return_value = False
        gone_policy.retry_after_in_milliseconds = 0

        def always_410(*args, **kwargs):
            raise create_410_partition_split_error()

        with pytest.raises(exceptions.CosmosHttpResponseError) as exc_info:
            _retry_utility.Execute(
                mock_client,
                MockGlobalEndpointManager(),
                always_410,
                request_obj,
                None,
                None,
                request,
            )

        assert exc_info.value.status_code == StatusCodes.GONE
        mock_client.refresh_routing_map_provider.assert_called_once_with(
            targeted_collection,
            None,
            feed_options,
        )
        gone_policy.pop_refresh_context.assert_called_once()

    def test_queryfeed_populates_capture_dict_from_options(self):
        """`__QueryFeed` must read the capture dict from `options` and
        populate it from the underlying response headers.

        This is the producer-side counterpart to the checkpoint tests
        above: it does not inject into the capture dict, it asserts that
        `__QueryFeed` itself does the population. Catches the
        `options`-vs-`kwargs` extraction regression.
        """
        # Build the connection without running __init__; only the attributes
        # used by the no-query (read-feed) branch of __QueryFeed are needed.
        conn = object.__new__(CosmosClientConnection)
        conn.default_headers = {}
        conn.last_response_headers = {}
        conn.availability_strategy = None
        conn.availability_strategy_executor = None
        conn._global_endpoint_manager = MockGlobalEndpointManager()
        conn._routing_map_provider = MockRoutingMapProvider()
        conn.session = None
        conn.connection_policy = MagicMock()

        capture_dict = {}
        options = {
            "_internal_response_headers_capture": capture_dict,
        }

        canned_headers = {HttpHeaders.Continuation: "checkpoint-from-real-queryfeed"}

        request_obj_mock = MagicMock(
            set_excluded_location_from_options=MagicMock(),
            set_availability_strategy=MagicMock(),
            headers={},
        )

        # Patch the heavy collaborators so the no-query branch can run without a real pipeline.
        with patch(
                 "azure.cosmos._cosmos_client_connection.base.GetHeaders",
                 return_value={},
             ), \
             patch(
                 "azure.cosmos._cosmos_client_connection.base.set_session_token_header"
             ), \
             patch(
                 "azure.cosmos._cosmos_client_connection.RequestObject",
                 return_value=request_obj_mock,
             ), \
             patch.object(
                 CosmosClientConnection,
                 "_CosmosClientConnection__Get",
                 return_value=(
                     {"Documents": [{"id": "1"}], "_count": 1},
                     canned_headers,
                 ),
             ) as mock_get:

            # Invoke the name-mangled private method directly.
            result, headers = conn._CosmosClientConnection__QueryFeed(
                "/dbs/db/colls/c/docs",
                "docs",
                "rid1",
                lambda r: r["Documents"],
                lambda _c, b: b,
                None,                # query=None -> read-feed branch -> __Get
                options,
                None,                # partition_key_range_id
            )

            assert mock_get.called, "expected __Get to be invoked on the no-query path"

        assert capture_dict.get(HttpHeaders.Continuation) == "checkpoint-from-real-queryfeed", (
            f"capture dict was not populated by __QueryFeed; got {capture_dict!r}. "
            "This indicates __QueryFeed is not reading "
            "'_internal_response_headers_capture' from options."
        )

        # The marker key must have been removed from options so it never
        # leaks downstream into header construction or RequestObject.
        assert "_internal_response_headers_capture" not in options, (
            "__QueryFeed should pop the capture marker out of options"
        )

        # Sanity check on the result tuple shape.
        assert result == [{"id": "1"}]
        assert headers is canned_headers

    def test_queryfeed_full_partition_key_count_uses_partition_key_routing(self):
        """Complete single-path and hierarchical keys must avoid EPK feed-range routing."""
        client = self._create_minimal_connection()
        client._query_compatibility_mode = client._QueryCompatibilityMode.Default
        client._routing_map_provider = MagicMock()
        client._routing_map_provider.get_overlapping_ranges.side_effect = AssertionError(
            "complete partition keys must not resolve EPK overlaps"
        )

        for partition_key, partition_key_header in (
            ("PowerCut", '["PowerCut"]'),
            (["tenant", "user"], '["tenant","user"]'),
        ):
            with self.subTest(partition_key=partition_key):
                seen_headers = []

                def post_side_effect(_path, _request_params, _query, req_headers, **_kwargs):
                    seen_headers.append(dict(req_headers))
                    return {"Documents": [30735986]}, {}

                with patch(
                    "azure.cosmos._cosmos_client_connection.base.GetHeaders",
                    return_value={HttpHeaders.PartitionKey: partition_key_header},
                ):
                    with patch(
                        "azure.cosmos._cosmos_client_connection.base.set_session_token_header",
                        return_value=None,
                    ):
                        with patch.object(
                            client,
                            "_CosmosClientConnection__Post",
                            side_effect=post_side_effect,
                        ):
                            docs, headers = client.QueryFeed(
                                path="/dbs/db/colls/c1/docs",
                                collection_id="rid-c1",
                                query="SELECT VALUE COUNT(1) FROM c",
                                options={
                                    "partitionKey": partition_key,
                                    "enableCrossPartitionQuery": False,
                                    "populateQueryMetrics": True,
                                },
                            )

                assert docs == [30735986]
                assert HttpHeaders.Continuation not in headers
                assert len(seen_headers) == 1
                assert seen_headers[0][HttpHeaders.PartitionKey] == partition_key_header
                assert HttpHeaders.PartitionKeyRangeID not in seen_headers[0]
                assert HttpHeaders.ReadFeedKeyType not in seen_headers[0]
                assert HttpHeaders.StartEpkString not in seen_headers[0]
                assert HttpHeaders.EndEpkString not in seen_headers[0]

        client._routing_map_provider.get_overlapping_ranges.assert_not_called()

    def test_queryfeed_hpk_prefix_count_keeps_split_safe_epk_routing(self):
        """A hierarchical-key prefix still spans logical partitions and uses EPK pagination."""
        client = self._create_minimal_connection()
        client._query_compatibility_mode = client._QueryCompatibilityMode.Default
        client._routing_map_provider = MagicMock()

        def overlap_side_effect(_rid, ranges, _options):
            requested = ranges[0]
            return [{
                "id": "0",
                "minInclusive": requested.min,
                "maxExclusive": requested.max,
            }]

        client._routing_map_provider.get_overlapping_ranges.side_effect = overlap_side_effect
        seen_headers = []

        def post_side_effect(_path, _request_params, _query, req_headers, **_kwargs):
            seen_headers.append(dict(req_headers))
            return {"Documents": [42]}, {}

        with patch(
            "azure.cosmos._cosmos_client_connection.base.GetHeaders",
            return_value={},
        ):
            with patch(
                "azure.cosmos._cosmos_client_connection.base.set_session_token_header",
                return_value=None,
            ):
                with patch.object(
                    client,
                    "_CosmosClientConnection__Post",
                    side_effect=post_side_effect,
                ):
                    docs, headers = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query="SELECT VALUE COUNT(1) FROM c",
                        options={},
                        prefix_partition_key_object=PartitionKey(
                            path=["/tenant", "/user"], kind="MultiHash"
                        ),
                        prefix_partition_key_value=["tenant"],
                    )

        assert docs == [42]
        assert HttpHeaders.Continuation not in headers
        assert len(seen_headers) == 1
        assert HttpHeaders.PartitionKey not in seen_headers[0]
        assert seen_headers[0][HttpHeaders.PartitionKeyRangeID] == "0"
        assert seen_headers[0][HttpHeaders.ReadFeedKeyType] == "EffectivePartitionKeyRange"
        assert client._routing_map_provider.get_overlapping_ranges.call_count >= 2

    def test_queryfeed_feed_range_legacy_inbound_single_partition_honors_and_emits_legacy(self):
        """Legacy inbound continuation is honored when feed_range currently maps to one partition."""
        client = self._create_minimal_connection()
        client._query_compatibility_mode = client._QueryCompatibilityMode.Default
        client._routing_map_provider = MagicMock()

        single_overlap = [{"id": "0", "minInclusive": "00", "maxExclusive": "FF"}]

        def overlap_side_effect(_rid, ranges, _opts):
            _ = ranges
            return single_overlap

        client._routing_map_provider.get_overlapping_ranges.side_effect = overlap_side_effect

        seen_request_continuations = []

        def post_side_effect(_path, _request_params, _query, req_headers, **_kwargs):
            seen_request_continuations.append(req_headers.get(HttpHeaders.Continuation))
            return {"Documents": [{"id": "doc-1"}]}, {HttpHeaders.Continuation: "legacy-next-token"}

        with patch("azure.cosmos._cosmos_client_connection.base.GetHeaders", return_value={}):
            with patch("azure.cosmos._cosmos_client_connection.base.set_session_token_header", return_value=None):
                with patch.object(client, "_CosmosClientConnection__Post", side_effect=post_side_effect):
                    docs, headers = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query="SELECT * FROM c",
                        options={"continuation": "legacy-inbound-token"},
                        feed_range={
                            "Range": {
                                "min": "00",
                                "max": "FF",
                                "isMinInclusive": True,
                                "isMaxInclusive": False,
                            }
                        },
                    )

        assert docs == [{"id": "doc-1"}]
        assert seen_request_continuations == ["legacy-inbound-token"]
        assert headers.get(HttpHeaders.Continuation) == "legacy-next-token"

    def test_queryfeed_feed_range_legacy_inbound_multi_partition_restarts_and_emits_v1(self):
        """Legacy inbound continuation is ignored when scope is multi-partition; outbound becomes v=1."""
        client = self._create_minimal_connection()
        client._query_compatibility_mode = client._QueryCompatibilityMode.Default
        client._routing_map_provider = MagicMock()

        child_left = {"id": "0", "minInclusive": "00", "maxExclusive": "7F"}
        child_right = {"id": "1", "minInclusive": "7F", "maxExclusive": "FF"}

        def overlap_side_effect(_rid, ranges, _opts):
            requested = ranges[0]
            if requested.min == "00" and requested.max == "FF":
                return [child_left, child_right]
            if requested.min == "00" and requested.max == "7F":
                return [child_left]
            if requested.min == "7F" and requested.max == "FF":
                return [child_right]
            return []

        client._routing_map_provider.get_overlapping_ranges.side_effect = overlap_side_effect

        seen_request_continuations = []

        def post_side_effect(_path, _request_params, _query, req_headers, **_kwargs):
            seen_request_continuations.append(req_headers.get(HttpHeaders.Continuation))
            return {"Documents": [{"id": "doc-1"}]}, {HttpHeaders.Continuation: "child-legacy-token"}

        with patch("azure.cosmos._cosmos_client_connection.base.GetHeaders", return_value={}):
            with patch("azure.cosmos._cosmos_client_connection.base.set_session_token_header", return_value=None):
                with patch.object(client, "_CosmosClientConnection__Post", side_effect=post_side_effect):
                    docs, headers = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query="SELECT * FROM c",
                        options={"continuation": "legacy-inbound-token"},
                        feed_range={
                            "Range": {
                                "min": "00",
                                "max": "FF",
                                "isMinInclusive": True,
                                "isMaxInclusive": False,
                            }
                        },
                    )

        assert docs == [{"id": "doc-1"}]
        assert seen_request_continuations == [None]
        outbound = headers.get(HttpHeaders.Continuation)
        decoded = _decode_token(outbound)
        assert decoded is not None
        assert decoded[_FIELD_VERSION] == _TOKEN_VERSION

    def test_queryfeed_feed_range_routing_lookup_failure_stamps_checkpoint(self):
        """A failure inside the mid-page routing-map lookup must stamp a resumable
        checkpoint into ``last_response_headers[Continuation]`` before re-raising,
        not just failures from the backend POST.
        """
        client = self._create_minimal_connection()
        client._query_compatibility_mode = client._QueryCompatibilityMode.Default
        client._routing_map_provider = MagicMock()

        single_overlap = [{"id": "0", "minInclusive": "00", "maxExclusive": "FF"}]
        routing_call_count = {"n": 0}

        def overlap_side_effect(_rid, _ranges, _opts):
            routing_call_count["n"] += 1
            # First call (legacy bridge classification) succeeds; the mid-page
            # iteration call fails so we exercise the widened try block.
            if routing_call_count["n"] >= 2:
                raise RuntimeError("routing-map-down")
            return single_overlap

        client._routing_map_provider.get_overlapping_ranges.side_effect = overlap_side_effect

        with patch("azure.cosmos._cosmos_client_connection.base.GetHeaders", return_value={}):
            with patch("azure.cosmos._cosmos_client_connection.base.set_session_token_header", return_value=None):
                with patch.object(client, "_CosmosClientConnection__Post") as post_mock:
                    with pytest.raises(RuntimeError, match="routing-map-down"):
                        client.QueryFeed(
                            path="/dbs/db/colls/c1/docs",
                            collection_id="rid-c1",
                            query="SELECT * FROM c",
                            options={"continuation": "legacy-inbound-token"},
                            feed_range={
                                "Range": {
                                    "min": "00",
                                    "max": "FF",
                                    "isMinInclusive": True,
                                    "isMaxInclusive": False,
                                }
                            },
                        )
                    post_mock.assert_not_called()

        # Checkpoint must be present so the caller can resume on retry.
        # Single-partition scope => legacy-format checkpoint (the original inbound token).
        continuation = client.last_response_headers.get(HttpHeaders.Continuation)
        assert continuation == "legacy-inbound-token"

    def test_queryfeed_mid_page_split_post_failure_stamps_structured_checkpoint(self):
        """A mid-page backend failure after split re-resolution must checkpoint as v=1.

        Start with a bridged legacy inbound token on a scope that initially maps to
        one partition, then simulate a split before the backend POST. The checkpoint
        written during exception handling must preserve both child sub-ranges.
        """
        client = self._create_minimal_connection()
        client._query_compatibility_mode = client._QueryCompatibilityMode.Default
        client._routing_map_provider = MagicMock()

        parent = {"id": "0", "minInclusive": "00", "maxExclusive": "FF"}
        child_left = {"id": "1", "minInclusive": "00", "maxExclusive": "7F"}
        child_right = {"id": "2", "minInclusive": "7F", "maxExclusive": "FF"}
        full_range_lookups = {"count": 0}

        def overlap_side_effect(_rid, ranges, _opts):
            requested = ranges[0]
            if requested.min == "00" and requested.max == "FF":
                full_range_lookups["count"] += 1
                if full_range_lookups["count"] == 1:
                    # Initial bridge classification: single partition.
                    return [parent]
                # After split: multi-partition for loop/checkpoint classification.
                return [child_left, child_right]
            if requested.min == "00" and requested.max == "7F":
                return [child_left]
            if requested.min == "7F" and requested.max == "FF":
                return [child_right]
            return []

        client._routing_map_provider.get_overlapping_ranges.side_effect = overlap_side_effect

        def post_side_effect(_path, _request_params, _query, _req_headers, **_kwargs):
            raise RuntimeError("backend-down-after-split")

        with patch("azure.cosmos._cosmos_client_connection.base.GetHeaders", return_value={}):
            with patch("azure.cosmos._cosmos_client_connection.base.set_session_token_header", return_value=None):
                with patch.object(client, "_CosmosClientConnection__Post", side_effect=post_side_effect):
                    with pytest.raises(RuntimeError, match="backend-down-after-split"):
                        client.QueryFeed(
                            path="/dbs/db/colls/c1/docs",
                            collection_id="rid-c1",
                            query="SELECT * FROM c",
                            options={"continuation": "legacy-inbound-token"},
                            feed_range={
                                "Range": {
                                    "min": "00",
                                    "max": "FF",
                                    "isMinInclusive": True,
                                    "isMaxInclusive": False,
                                }
                            },
                        )

        checkpoint = client.last_response_headers.get(HttpHeaders.Continuation)
        decoded = _decode_token(checkpoint)
        assert decoded is not None
        assert decoded[_FIELD_VERSION] == _TOKEN_VERSION
        assert len(decoded["c"]) == 2

    def test_queryfeed_v1_inbound_token_explodes_head_on_resume(self):
        """Resume with a structured continuation token whose head range now spans
        two partitions. The loop must send one request per child across two
        pages and forward the parent's backend continuation to each child so
        results are not replayed from the start.
        """
        client = self._create_minimal_connection()
        client._query_compatibility_mode = client._QueryCompatibilityMode.Default
        client._routing_map_provider = MagicMock()

        child_left = {"id": "1", "minInclusive": "00", "maxExclusive": "7F"}
        child_right = {"id": "2", "minInclusive": "7F", "maxExclusive": "FF"}

        def overlap_side_effect(_rid, ranges, _opts):
            requested = ranges[0]
            if requested.min == "00" and requested.max == "FF":
                return [child_left, child_right]
            if requested.min == "00" and requested.max == "7F":
                return [child_left]
            if requested.min == "7F" and requested.max == "FF":
                return [child_right]
            return []

        client._routing_map_provider.get_overlapping_ranges.side_effect = overlap_side_effect

        feed_range_dict = {
            "Range": {
                "min": "00",
                "max": "FF",
                "isMinInclusive": True,
                "isMaxInclusive": False,
            }
        }
        full_range = routing_range.Range(
            range_min="00",
            range_max="FF",
            isMinInclusive=True,
            isMaxInclusive=False,
        )
        query_text = "SELECT * FROM c"
        # Build a structured continuation token whose single entry covers the
        # full range and carries a backend continuation that must be forwarded
        # to both children once the head is split.
        inbound_token_payload = {
            "v": 1,
            _FIELD_COLLECTION_RID: "rid-c1",
            _FIELD_QUERY_HASH: _hash_query_spec(query_text),
            _FIELD_FEEDRANGE_HASH: _hash_feed_range(full_range),
            _FIELD_CONTINUATIONS: [
                {
                    "min": "00",
                    "max": "FF",
                    "isMinInclusive": True,
                    "isMaxInclusive": False,
                    _FIELD_BACKEND_CONTINUATION: "parent-bc",
                }
            ],
        }
        inbound_token = _encode_token(inbound_token_payload)

        seen_request_continuations = []
        seen_pkr_ids = []
        post_call_count = {"n": 0}

        def post_side_effect(_path, _request_params, _query, req_headers, **_kwargs):
            post_call_count["n"] += 1
            seen_request_continuations.append(req_headers.get(HttpHeaders.Continuation))
            seen_pkr_ids.append(req_headers.get(HttpHeaders.PartitionKeyRangeID))
            # Each child returns one document and signals "drained" by
            # returning a None continuation so the next call targets the
            # next child.
            return (
                {"Documents": [{"id": f"doc-{post_call_count['n']}"}]},
                {HttpHeaders.Continuation: None},
            )

        with patch("azure.cosmos._cosmos_client_connection.base.GetHeaders", return_value={}):
            with patch("azure.cosmos._cosmos_client_connection.base.set_session_token_header", return_value=None):
                with patch.object(client, "_CosmosClientConnection__Post", side_effect=post_side_effect):
                    # First page: should send a request to the left child with
                    # the original backend continuation.
                    docs_p1, headers_p1 = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query=query_text,
                        options={"continuation": inbound_token},
                        feed_range=feed_range_dict,
                    )

                    outbound_p1 = headers_p1.get(HttpHeaders.Continuation)
                    decoded_p1 = _decode_token(outbound_p1)
                    assert decoded_p1 is not None, (
                        "Page 1 outbound continuation must be a structured "
                        f"token after the head is split; got {outbound_p1!r}"
                    )
                    assert decoded_p1[_FIELD_VERSION] == _TOKEN_VERSION
                    assert len(decoded_p1[_FIELD_CONTINUATIONS]) == 1, (
                        "After draining the left child, only the right child "
                        "should remain in the outbound token; got "
                        f"{decoded_p1[_FIELD_CONTINUATIONS]!r}"
                    )
                    surviving = decoded_p1[_FIELD_CONTINUATIONS][0]
                    assert surviving["min"] == "7F" and surviving["max"] == "FF", (
                        "The remaining entry must be the right child's range; "
                        f"got {surviving!r}"
                    )
                    assert surviving.get(_FIELD_BACKEND_CONTINUATION) == "parent-bc", (
                        "The remaining child must carry the parent's backend "
                        f"continuation forward; got bc={surviving.get(_FIELD_BACKEND_CONTINUATION)!r}"
                    )

                    # Second page: should send a request to the right child
                    # with the same backend continuation.
                    docs_p2, headers_p2 = client.QueryFeed(
                        path="/dbs/db/colls/c1/docs",
                        collection_id="rid-c1",
                        query=query_text,
                        options={"continuation": outbound_p1},
                        feed_range=feed_range_dict,
                    )

        assert post_call_count["n"] == 2, (
            "Expected exactly one request per child across the two pages; "
            f"got {post_call_count['n']} request(s)"
        )
        assert seen_request_continuations == ["parent-bc", "parent-bc"], (
            "Each child must receive the parent's backend continuation; "
            f"got {seen_request_continuations!r}"
        )
        assert seen_pkr_ids == [child_left["id"], child_right["id"]], (
            "Expected one request per child range id in left-to-right order; "
            f"got {seen_pkr_ids!r}"
        )
        assert docs_p1 == [{"id": "doc-1"}], (
            f"Page 1 should return only the left child's document; got {docs_p1!r}"
        )
        assert docs_p2 == [{"id": "doc-2"}], (
            f"Page 2 should return only the right child's document; got {docs_p2!r}"
        )
        outbound_p2 = headers_p2.get(HttpHeaders.Continuation)
        assert outbound_p2 in (None, "", b""), (
            "Expected an empty outbound continuation after both children are "
            f"drained; got {outbound_p2!r}"
        )


if __name__ == "__main__":
    unittest.main()
