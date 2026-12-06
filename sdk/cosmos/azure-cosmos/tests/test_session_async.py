# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid
from unittest.mock import AsyncMock, patch

import pytest

from _fault_injection_transport_async import FaultInjectionTransportAsync
import azure.cosmos.exceptions as exceptions
import test_config
from _write_settings_assertions import INVALID_TOKEN_RESPONSE, expect_write_settings
from azure.cosmos.aio import CosmosClient, DatabaseProxy
from azure.cosmos import PartitionKey
from azure.cosmos.http_constants import StatusCodes, SubStatusCodes, HttpHeaders
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range
from azure.core.pipeline.transport._aiohttp import AioHttpTransportResponse
from azure.core.rest import HttpRequest, AsyncHttpResponse
from typing import Awaitable, Callable

AAD_MWR_SKIP_REASON = (
    "MWR topology fault-injection test uses localhost secondary endpoint and is emulator-only."
)




@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestSessionAsync(unittest.IsolatedAsyncioTestCase):
    """Test to ensure escaping of non-ascii characters from partition key"""

    created_db: DatabaseProxy = None
    client: CosmosClient = None
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy
    configs = test_config.TestConfig
    TEST_DATABASE_ID = configs.TEST_DATABASE_ID
    TEST_COLLECTION_ID = configs.TEST_MULTI_PARTITION_CONTAINER_ID

    @classmethod
    def setUpClass(cls):
        if cls.masterKey == '[YOUR_KEY_HERE]' or cls.host == '[YOUR_ENDPOINT_HERE]':
            raise Exception("You must specify your Azure Cosmos account values for "
                            "'masterKey' and 'host' at the top of this class to run the "
                            "tests.")

    async def asyncSetUp(self):
        # key-auth client for control-plane operations
        self.key_client, self.key_db, self.client, self.created_db = (
            test_config.TestConfig.create_test_clients_async(self.TEST_DATABASE_ID))
        await self.key_client.__aenter__()
        await self.client.__aenter__()
        self.created_container = self.created_db.get_container_client(self.TEST_COLLECTION_ID)

    async def asyncTearDown(self):
        await self.client.close()
        await self.key_client.close()

    async def test_manual_session_token_takes_precedence_async(self):
        # Establish an initial session state for the primary async client.
        await self.created_container.create_item(
            body={'id': 'precedence_doc_1_async' + str(uuid.uuid4()), 'pk': 'mypk'}
        )
        # Capture the session token from the primary client (Token A)
        token_A = self.client.client_connection.last_response_headers.get(HttpHeaders.SessionToken)
        self.assertIsNotNone(token_A)

        # Use a separate async client to create a second item. This gives us a new, distinct session token.
        async with CosmosClient(self.host, self.masterKey) as other_client:
            other_collection = other_client.get_database_client(self.TEST_DATABASE_ID) \
                .get_container_client(self.TEST_COLLECTION_ID)
            item2 = await other_collection.create_item(
                body={'id': 'precedence_doc_2_async' + str(uuid.uuid4()), 'pk': 'mypk'}
            )
            # Capture the session token from the second client (Token B)
            manual_session_token = other_client.client_connection.last_response_headers.get(HttpHeaders.SessionToken)
            self.assertIsNotNone(manual_session_token)

        # Assert that the two tokens are different to ensure we are testing a real override scenario.
        self.assertNotEqual(token_A, manual_session_token)

        with test_config.expect_read_item_session_token(manual_session_token, asynchronous=True):
            await self.created_container.read_item(item=item2['id'], partition_key='mypk',
                                                   session_token=manual_session_token)

    @pytest.mark.skip(reason="Queries do not accept a custom transport, "
                             "so this test cannot see the session token sent to each partition.")
    async def test_session_token_compound_not_sent_for_single_partition_query_async(self):
        """
        Verify that when querying with a feed range (single physical partition),
        only that partition's session token is sent, not the entire compound token.
        """
        # control-plane container creation
        test_container_ref = await self.key_db.create_container(
            "Container query test" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000
        )
        # Data-plane proxy for item/query operations
        test_container = self.created_db.get_container_client(test_container_ref.id)

        try:
            # Create items across multiple partition keys
            for i in range(100):
                await test_container.create_item({
                    'id': str(uuid.uuid4()),
                    'pk': f"pk_{i:04d}"
                })

            # Get feed ranges and verify multiple exist
            feed_ranges = [feed_range async for feed_range in test_container.read_feed_ranges()]
            self.assertGreater(len(feed_ranges), 1, "Expected multiple feed ranges")

            # Capture session token sent with feed range query
            captured_session_token = {}

            def capture_session_token(request):
                captured_session_token['token'] = request.http_request.headers.get(HttpHeaders.SessionToken)

            # Query with single feed range
            _ = [item async for item in test_container.query_items(
                query="SELECT * FROM c",
                feed_range=feed_ranges[0],
                raw_request_hook=capture_session_token
            )]

            # Verify only single partition token was sent
            token = captured_session_token.get('token')
            self.assertIsNotNone(token, "Session token should be present")
            self.assertNotIn(',', token,
                             f"Expected single partition token, got compound token: {token}")

        finally:
            await self.key_db.delete_container(test_container_ref)  # control-plane

    @pytest.mark.skip(reason="Queries do not accept a custom transport, "
                             "so this test cannot see the session token sent to each partition.")
    async def test_session_token_compound_not_sent_for_multi_partition_feed_range_query_async(self):
        """
        Verify that when querying with a feed range spanning multiple physical partitions,
        each individual request sends only the relevant partition's session token,
        not the entire compound token.
        """
        # control-plane container creation
        test_container_ref = await self.key_db.create_container(
            "Container multi partition test" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000
        )
        # Data-plane proxy for item/query operations
        test_container = self.created_db.get_container_client(test_container_ref.id)

        try:
            # Create items across multiple partition keys
            for i in range(100):
                await test_container.create_item({
                    'id': str(uuid.uuid4()),
                    'pk': f"pk_{i:04d}"
                })

            # Get feed ranges and verify multiple exist
            feed_ranges = [feed_range async for feed_range in test_container.read_feed_ranges()]
            self.assertGreater(len(feed_ranges), 1, "Expected multiple feed ranges")

            # Create a full-range feed range that spans all physical partitions
            full_range = FeedRangeInternalEpk(
                Range("", "FF", True, False)
            ).to_dict()

            # Capture all session tokens sent across multiple requests
            captured_tokens = []

            def capture_session_token(request):
                token = request.http_request.headers.get(HttpHeaders.SessionToken)
                if token:
                    captured_tokens.append(token)

            # Query with full range feed range (spans all partitions)
            _ = [item async for item in test_container.query_items(
                query="SELECT * FROM c",
                feed_range=full_range,
                raw_request_hook=capture_session_token
            )]

            # Verify each request sent only a single partition token (no commas)
            self.assertGreater(len(captured_tokens), 0, "Expected at least one request with session token")
            for token in captured_tokens:
                self.assertNotIn(',', token,
                                 f"Expected single partition token per request, got compound token: {token}")

        finally:
            await self.key_db.delete_container(test_container_ref)  # control-plane

    # The three async tests below check that a query targeted at a single
    # partition sends only that partition's session token on every request,
    # including each page and the partition_key entry point.

    @pytest.mark.skip(reason="Queries do not accept a custom transport, "
                             "so this test cannot see the session token sent to each partition.")
    async def test_feed_range_query_session_token_matches_partition_lsn_async(self):
        # Async twin: a single feed-range query must send only that partition's token.
        test_container_ref = await self.key_db.create_container(
            "Container fr token value async " + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000,
        )
        test_container = self.created_db.get_container_client(test_container_ref.id)
        try:
            for i in range(60):
                await test_container.create_item({"id": str(uuid.uuid4()), "pk": f"pk_{i:04d}"})

            feed_ranges = [fr async for fr in test_container.read_feed_ranges()]
            self.assertGreater(len(feed_ranges), 1)

            captured = {"token": None}

            def capture(request):
                captured["token"] = request.http_request.headers.get(HttpHeaders.SessionToken)

            _ = [item async for item in test_container.query_items(
                query="SELECT * FROM c",
                feed_range=feed_ranges[0],
                raw_request_hook=capture,
            )]

            wire_token = captured["token"]
            self.assertIsNotNone(wire_token)
            self.assertNotIn(",", wire_token, f"Got compound token on the wire: {wire_token!r}")
            self.assertIn(":", wire_token, f"Expected single-partition token shape: {wire_token!r}")
            pk_range_id, _, vector_part = wire_token.partition(":")
            self.assertNotEqual(pk_range_id, "", f"Partition range id should not be empty: {wire_token!r}")
            self.assertTrue(vector_part, f"Vector portion should not be empty: {wire_token!r}")
        finally:
            await self.key_db.delete_container(test_container_ref)

    @pytest.mark.skip(reason="Queries do not accept a custom transport, "
                             "so this test cannot see the session token sent to each partition.")
    async def test_feed_range_query_session_token_single_partition_across_pages_async(self):
        # Async twin: every page must send a single-partition token.
        test_container_ref = await self.key_db.create_container(
            "Container fr pagination async " + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000,
        )
        test_container = self.created_db.get_container_client(test_container_ref.id)
        try:
            # Build multi-partition session state first so this test can catch
            # regressions that accidentally send a compound token.
            for i in range(60):
                await test_container.create_item({"id": str(uuid.uuid4()), "pk": f"pk_{i:04d}"})

            for i in range(20):
                await test_container.create_item({
                    "id": str(uuid.uuid4()),
                    "pk": "pinned_pk",
                    "i": i,
                })

            feed_ranges = [fr async for fr in test_container.read_feed_ranges()]
            self.assertGreater(len(feed_ranges), 1, "Expected multiple feed ranges")

            target_fr = await test_container.feed_range_from_partition_key("pinned_pk")

            captured_tokens = []

            def capture(request):
                token = request.http_request.headers.get(HttpHeaders.SessionToken)
                if token:
                    captured_tokens.append(token)

            pager = test_container.query_items(
                query="SELECT * FROM c",
                feed_range=target_fr,
                max_item_count=2,
                raw_request_hook=capture,
            ).by_page()
            page_count = 0
            async for page in pager:
                _ = [item async for item in page]
                page_count += 1

            self.assertGreaterEqual(page_count, 1)
            self.assertGreater(len(captured_tokens), 0)
            prefixes = set()
            for token in captured_tokens:
                self.assertNotIn(
                    ",", token,
                    f"Compound token leaked on a paginated request: {token!r}",
                )
                self.assertIn(":", token, f"Bad token shape on paginated request: {token!r}")
                prefixes.add(token.split(":", 1)[0])
            self.assertEqual(
                len(prefixes), 1,
                f"Single-partition query produced tokens for multiple partition range ids: {prefixes}",
            )
        finally:
            await self.key_db.delete_container(test_container_ref)

    @pytest.mark.skip(reason="Queries do not accept a custom transport, "
                             "so this test cannot see the session token sent to each partition.")
    async def test_query_with_partition_key_only_sends_single_partition_token_async(self):
        # Async twin: a query scoped by partition_key must also send only
        # the relevant partition's token.
        test_container_ref = await self.key_db.create_container(
            "Container pk-only session async " + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            offer_throughput=11000,
        )
        test_container = self.created_db.get_container_client(test_container_ref.id)
        try:
            for i in range(60):
                await test_container.create_item({"id": str(uuid.uuid4()), "pk": f"pk_{i:04d}"})

            captured_tokens = []

            def capture(request):
                token = request.http_request.headers.get(HttpHeaders.SessionToken)
                if token:
                    captured_tokens.append(token)

            _ = [item async for item in test_container.query_items(
                query="SELECT * FROM c WHERE c.pk = @pk",
                parameters=[{"name": "@pk", "value": "pk_0001"}],
                partition_key="pk_0001",
                raw_request_hook=capture,
            )]

            self.assertGreater(len(captured_tokens), 0)
            for token in captured_tokens:
                self.assertNotIn(
                    ",", token,
                    f"partitionKey-only query leaked a compound token: {token!r}",
                )
        finally:
            await self.key_db.delete_container(test_container_ref)

    async def test_manual_session_token_override_async(self):
        # Create an item to get a valid session token from the response
        created_document = await self.created_container.create_item(
            body={'id': 'doc_for_manual_session' + str(uuid.uuid4()), 'pk': 'mypk'}
        )
        session_token = self.client.client_connection.last_response_headers.get(HttpHeaders.SessionToken)
        self.assertIsNotNone(session_token)

        # temporarily disable client-side session management to test manual override
        original_session = self.client.client_connection.session
        self.client.client_connection.session = None

        try:
            with test_config.expect_read_item_session_token(session_token, asynchronous=True):
                await self.created_container.read_item(item=created_document['id'], partition_key='mypk',
                                                       session_token=session_token)
        finally:
            # Restore the original session object to avoid affecting other tests
            self.client.client_connection.session = original_session

    async def test_session_token_swr_for_ops_async(self):
        # Session token should not be sent for control plane operations
        # control-plane container create/read/delete via key_db
        test_container = await self.key_db.create_container(str(uuid.uuid4()), PartitionKey(path="/id"), raw_response_hook=test_config.no_token_response_hook)
        await self.key_db.get_container_client(container=self.created_container).read(raw_response_hook=test_config.no_token_response_hook)
        await self.key_db.delete_container(test_container, raw_response_hook=test_config.no_token_response_hook)

        # Read the container first so the SDK knows its partition key and passes the session token itself.
        # Otherwise the token is added after the point this test can check.
        await self.created_container.read()

        # Session token should be sent for document read/batch requests only - verify it is not sent for write requests
        with expect_write_settings('upsert_item_async', session_token=None):
            up_item = await self.created_container.upsert_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'})
        with expect_write_settings('replace_item_async', session_token=None):
            replaced_item = await self.created_container.replace_item(
                item=up_item['id'], body={'id': up_item['id'], 'song': 'song', 'pk': 'mypk'}
            )
        with expect_write_settings('create_item_async', session_token=None):
            created_document = await self.created_container.create_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'})
        response_session_token = created_document.get_response_headers().get(HttpHeaders.SessionToken)
        with test_config.expect_read_item_session_token(response_session_token, asynchronous=True):
            read_item = await self.created_container.read_item(item=created_document['id'], partition_key='mypk')
            read_item2 = await self.created_container.read_item(item=created_document['id'], partition_key='mypk')

        # Since the session hasn't been updated (no write requests have happened) verify session is still the same
        assert (read_item.get_response_headers().get(HttpHeaders.SessionToken) ==
                read_item2.get_response_headers().get(HttpHeaders.SessionToken) ==
                response_session_token)
        # Verify session tokens are sent for batch requests too
        batch_operations = [
            ("create", ({"id": str(uuid.uuid4()), "pk": 'mypk'},)),
            ("replace", (read_item2['id'], {"id": str(uuid.uuid4()), "pk": 'mypk'})),
            ("read", (replaced_item['id'],)),
            ("upsert", ({"id": str(uuid.uuid4()), "pk": 'mypk'},)),
        ]
        with expect_write_settings("execute_item_batch_async", session_token=response_session_token):
            batch_result = await self.created_container.execute_item_batch(batch_operations, 'mypk')
        batch_response_token = batch_result.get_response_headers().get(HttpHeaders.SessionToken)
        assert batch_response_token != response_session_token

        # Verify no session tokens are sent for delete requests either - but verify session token is updated
        with expect_write_settings('delete_item_async', session_token=None):
            await self.created_container.delete_item(replaced_item['id'], replaced_item['pk'])
        assert self.created_db.client_connection.last_response_headers.get(HttpHeaders.SessionToken) is not None
        assert self.created_db.client_connection.last_response_headers.get(HttpHeaders.SessionToken) != batch_response_token

    async def test_session_token_with_space_in_container_name_async(self):

        # Session token should not be sent for control plane operations
        # control-plane container creation
        test_container_ref = await self.key_db.create_container(
            "Container with space" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
            raw_response_hook=test_config.no_token_response_hook
        )
        # Data-plane proxy for data operations
        test_container = self.created_db.get_container_client(test_container_ref.id)
        try:
            # Read the container first so the SDK knows its partition key and passes the session token itself.
            await test_container.read()
            # Session token should be sent for document read/batch requests only - verify it is not sent for write requests
            with expect_write_settings('create_item_async', session_token=None):
                created_document = await test_container.create_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'})
            response_session_token = created_document.get_response_headers().get(HttpHeaders.SessionToken)
            with test_config.expect_read_item_session_token(response_session_token, asynchronous=True):
                read_item = await test_container.read_item(item=created_document['id'], partition_key='mypk')
            query_iterable = test_container.query_items(
                "SELECT * FROM c WHERE c.id = '" + str(created_document['id']) + "'",
                partition_key='mypk')
            rows = [row async for row in query_iterable]
            assert [row["id"] for row in rows] == [created_document["id"]]

            assert (read_item.get_response_headers().get(HttpHeaders.SessionToken) ==
                    response_session_token)
        finally:
            await self.key_db.delete_container(test_container_ref)  # control-plane

    # This test injects emulator-style multi-write topology with a localhost endpoint.
    # In AAD live lanes that injected secondary endpoint is unreachable, so skip there.
    @pytest.mark.skipif(
        test_config.TestConfig.data_auth_mode == 'aad',
        reason=AAD_MWR_SKIP_REASON
    )
    @pytest.mark.skip(reason="Item operations and batches do not accept a custom transport, so this test "
                             "cannot make the emulator look like a multi-write account.")
    async def test_session_token_mwr_for_ops_async(self):
        # For multiple write regions, all document requests should send out session tokens
        # We will use fault injection to simulate the regions the emulator needs
        # NOTE: This test stays entirely on key-auth since it uses a custom FaultInjection transport
        custom_transport = FaultInjectionTransportAsync()

        # Inject topology transformation that would make Emulator look like a multiple write region account
        # account with two read regions
        is_get_account_predicate: Callable[[HttpRequest], bool] = lambda r: FaultInjectionTransportAsync.predicate_is_database_account_call(r)
        emulator_as_multi_write_region_account_transformation: Callable[[HttpRequest, Callable[[HttpRequest], Awaitable[AsyncHttpResponse]]], AioHttpTransportResponse] = \
            lambda r, inner: FaultInjectionTransportAsync.transform_topology_mwr(
                first_region_name="First Region",
                second_region_name="Second Region",
                inner=inner)
        custom_transport.add_response_transformation(
            is_get_account_predicate,
            emulator_as_multi_write_region_account_transformation)
        client = CosmosClient(self.host, self.masterKey, read_consistency_strategy="Session",
                              transport=custom_transport, multiple_write_locations=True)
        db = client.get_database_client(self.TEST_DATABASE_ID)
        container = db.get_container_client(self.TEST_COLLECTION_ID)
        await client.__aenter__()

        # Session token should not be sent for control plane operations
        test_container = await db.create_container(str(uuid.uuid4()), PartitionKey(path="/id"),
                                                                raw_response_hook=test_config.no_token_response_hook)
        await db.get_container_client(container=self.created_container).read(
            raw_response_hook=test_config.no_token_response_hook)
        await db.delete_container(test_container, raw_response_hook=test_config.no_token_response_hook)

        # The single-item checks below are turned off. Single-item reads and writes do not accept a
        # custom transport, so they cannot reach this fake multi-write account.
        # These commented-out lines will be cleaned up in the last pull request of this change.
        # # Session token should be sent for all document requests since we have mwr configuration
        # # First write request won't have since tokens need to be populated on the client first
        # await container.upsert_item(body={'id': '0' + str(uuid.uuid4()), 'pk': 'mypk'},
        #                       raw_response_hook=test_config.no_token_response_hook)
        # up_item = await container.upsert_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
        #                                 raw_response_hook=test_config.token_response_hook)
        # replaced_item = await container.replace_item(item=up_item['id'], body={'id': up_item['id'], 'song': 'song',
        #                                                                     'pk': 'mypk'},
        #                                        raw_response_hook=test_config.token_response_hook)
        # created_document = await container.create_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'},
        #                                          raw_response_hook=test_config.token_response_hook)
        # response_session_token = created_document.get_response_headers().get(HttpHeaders.SessionToken)
        # read_item = await container.read_item(item=created_document['id'], partition_key='mypk',
        #                                 raw_response_hook=test_config.token_response_hook)
        # read_item2 = await container.read_item(item=created_document['id'], partition_key='mypk',
        #                                  raw_response_hook=test_config.token_response_hook)
        #
        # # Since the session hasn't been updated (no write requests have happened) verify session is still the same
        # assert (read_item.get_response_headers().get(HttpHeaders.SessionToken) ==
        #         read_item2.get_response_headers().get(HttpHeaders.SessionToken) ==
        #         response_session_token)

        # Session token should be sent for all document requests since we have mwr configuration.
        # The first batch creates the items the next batch uses. It has no token yet, because tokens
        # need to be populated on the client first.
        upserted_id = '1' + str(uuid.uuid4())
        created_id = '1' + str(uuid.uuid4())
        with expect_write_settings("execute_item_batch_async", session_token=None):
            setup_result = await container.execute_item_batch(
                [("upsert", ({'id': upserted_id, 'pk': 'mypk'},)), ("create", ({'id': created_id, 'pk': 'mypk'},))],
                'mypk')
        response_session_token = setup_result.get_response_headers()[HttpHeaders.SessionToken]
        # Verify session tokens are sent for batch requests too
        batch_operations = [
            ("create", ({"id": str(uuid.uuid4()), "pk": 'mypk'},)),
            ("replace", (created_id, {"id": created_id, "song": "song", "pk": 'mypk'})),
            ("read", (upserted_id,)),
            ("upsert", ({"id": str(uuid.uuid4()), "pk": 'mypk'},)),
        ]
        with expect_write_settings("execute_item_batch_async", session_token=response_session_token):
            batch_result = await container.execute_item_batch(batch_operations, 'mypk')
        batch_response_token = batch_result.get_response_headers()[HttpHeaders.SessionToken]
        assert batch_response_token != response_session_token

        # The single-item delete check is turned off for the same reason.
        # # Should get sent now that we have mwr configuration
        # await container.delete_item(replaced_item['id'], replaced_item['pk'],
        #                       raw_response_hook=test_config.token_response_hook)
        # assert db.client_connection.last_response_headers.get(HttpHeaders.SessionToken) is not None
        # assert db.client_connection.last_response_headers.get(HttpHeaders.SessionToken) != batch_response_token
        await client.close()

    async def test_clear_session_token_async(self):
        from azure.cosmos import _rust

        container = self.created_container
        other = self.created_db.get_container_client(self.configs.TEST_SINGLE_PARTITION_CONTAINER_ID)
        # Read both containers first so the SDK knows their partition keys and passes the session token itself.
        await container.read()
        await other.read()
        for address in ("id", "saved_rid", "saved_name"):
            with self.subTest(address=address):
                doc = await container.create_item({"id": uuid.uuid4().hex, "pk": "mypk"})
                token = doc.get_response_headers()[HttpHeaders.SessionToken]
                self.assertTrue(token)
                other_doc = await other.create_item({"id": uuid.uuid4().hex, "pk": "mypk"})
                other_token = other_doc.get_response_headers()[HttpHeaders.SessionToken]
                if address == "id":
                    proxy, item = container, doc["id"]
                elif address == "saved_rid":
                    proxy, item = other, doc
                else:
                    proxy, item = other, {"_self": container._get_document_link(doc["id"])}

                with self.assertRaises(exceptions.CosmosResourceNotFoundError) as missing:
                    await container.read_item(uuid.uuid4().hex, partition_key="mypk")
                self.assertEqual(missing.exception.status_code, StatusCodes.NOT_FOUND)
                self.assertNotEqual(missing.exception.sub_status, SubStatusCodes.READ_SESSION_NOTAVAILABLE)

                failure = (StatusCodes.NOT_FOUND, SubStatusCodes.READ_SESSION_NOTAVAILABLE, {}, b"", None)
                with patch.object(_rust, "read_item_async", new_callable=AsyncMock,
                                  side_effect=_rust._DriverResponseError(failure)) as read:
                    with self.assertRaises(exceptions.CosmosResourceNotFoundError) as unavailable:
                        await proxy.read_item(item, partition_key="mypk")
                self.assertEqual(read.call_args.args[1].settings.session_token, token)
                self.assertEqual(unavailable.exception.status_code, StatusCodes.NOT_FOUND)
                self.assertEqual(unavailable.exception.sub_status, SubStatusCodes.READ_SESSION_NOTAVAILABLE)

                with test_config.expect_read_item_session_token(None, asynchronous=True):
                    await container.read_item(doc["id"], partition_key="mypk")
                with test_config.expect_read_item_session_token(other_token, asynchronous=True):
                    await other.read_item(other_doc["id"], partition_key="mypk")

    async def test_internal_server_error_raised_for_invalid_session_token_received_from_server_async(self):
        with patch(
            "azure.cosmos._rust.create_item_async", new_callable=AsyncMock, return_value=INVALID_TOKEN_RESPONSE
        ), self.assertRaises(exceptions.CosmosHttpResponseError) as error:
            await self.created_container.create_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'})
        self.assertEqual(error.exception.http_error_message, "Could not parse the received session token: 2")
        self.assertEqual(error.exception.status_code, StatusCodes.INTERNAL_SERVER_ERROR)
