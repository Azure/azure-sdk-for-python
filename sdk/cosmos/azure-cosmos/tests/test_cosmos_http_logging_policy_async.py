# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Tests for the CosmosHttpLoggingPolicy."""
import asyncio
import unittest
import uuid
import logging

import pytest

import azure.cosmos.aio._cosmos_client as cosmos_client
from azure.cosmos import PartitionKey
from azure.cosmos.exceptions import CosmosHttpResponseError
import test_config
from _fault_injection_transport_async import FaultInjectionTransportAsync
from test_fault_injection_transport_async import TestFaultInjectionTransportAsync

from test_cosmos_http_logging_policy import create_logger, L1, L2, CONFIG, \
    get_locations_list, FilterStatusCode, _ACTIVITY_ID_LOG_SKIP

try:
    from unittest.mock import Mock
except ImportError:  # python < 3.3
    from mock import Mock  # type: ignore

@pytest.mark.cosmosEmulator
class TestCosmosHttpLoggerAsync(unittest.IsolatedAsyncioTestCase):
    mock_handler_diagnostic = None
    mock_handler_default = None
    config = test_config.TestConfig
    host = config.host
    masterKey = config.masterKey
    connectionPolicy = config.connectionPolicy

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

    async def asyncSetUp(self):
        self.mock_handler_default = test_config.MockHandler()
        self.mock_handler_diagnostic = test_config.MockHandler()
        self.mock_handler_filtered_diagnostic = test_config.MockHandler()
        self.mock_handler_activity_id = test_config.MockHandler()
        # Add filter to the filtered diagnostics handler

        self.mock_handler_filtered_diagnostic.addFilter(FilterStatusCode())

        self.logger = logging.getLogger("azure.cosmos")
        self.logger.setLevel(logging.INFO)

        self.client_default = None
        self.client_diagnostic = None
        self.client_filtered_diagnostic = None
        self.client_activity_id = None
        self.client_grandchild_logger = None

    async def asyncTearDown(self):
        if self.client_default:
            await self.client_default.close()
        if self.client_diagnostic:
            await self.client_diagnostic.close()
        if self.client_filtered_diagnostic:
            await self.client_filtered_diagnostic.close()
        if self.client_activity_id:
            await self.client_activity_id.close()
        if self.client_grandchild_logger:
            await self.client_grandchild_logger.close()

    async def test_default_http_logging_policy_async(self):
        self.logger.addHandler(self.mock_handler_default)
        # Create a client with the default logging policy
        self.client_default = cosmos_client.CosmosClient(self.host, self.masterKey,
                                                         read_consistency_strategy="Session", logger=self.logger)
        await self.client_default.__aenter__()
        # Test if we can log info from creating a database
        database_id = test_config.unique_database_id("logging")
        await self.client_default.create_database(id=database_id)

        assert all(m.levelname == 'INFO' for m in self.mock_handler_default.messages)
        messages_request = self.mock_handler_default.messages[0].message.split("\n")
        messages_response = self.mock_handler_default.messages[1].message.split("\n")
        assert messages_request[1] == "Request method: 'GET'"
        assert 'Request headers:' in messages_request[2]
        assert messages_request[-1] == 'No body was attached to the request'
        assert messages_response[0] == 'Response status: 200'
        assert 'Response headers:' in messages_response[1]

        self.mock_handler_default.reset()
        self.logger.removeHandler(self.mock_handler_default)

        # delete database
        await self.client_default.delete_database(database_id)

    async def test_cosmos_http_logging_policy_async(self):
        self.logger.addHandler(self.mock_handler_diagnostic)
        # Create a client with the diagnostic logging policy
        self.client_diagnostic = cosmos_client.CosmosClient(self.host, self.masterKey,
                                                            read_consistency_strategy="Session", logger=self.logger,
                                                            enable_diagnostics_logging=True)
        await self.client_diagnostic.__aenter__()
        # give time to background health check to run
        await asyncio.sleep(1)
        # Test if we can log into from reading a database
        database_id = test_config.unique_database_id("logging")
        await self.client_diagnostic.create_database(id=database_id)
        assert all(m.levelname == 'INFO' for m in self.mock_handler_diagnostic.messages)
        # Check that we made a databaseaccount read request only once and that we only logged it once
        messages_request = self.mock_handler_diagnostic.messages[0]
        messages_response = self.mock_handler_diagnostic.messages[1]
        elapsed_time = messages_response.duration
        assert "databaseaccount" == messages_request.resource_type
        assert messages_request.verb == "GET"
        assert 200 == messages_response.status_code
        assert "Read" == messages_request.operation_type
        assert elapsed_time is not None
        assert "Response headers" in messages_response.message
        # Verify we only have a total of 6 logged messages: 4 from databaseaccount read and 2 from create database
        assert len(self.mock_handler_diagnostic.messages) == 6
        # Test if we can log into from creating a database
        # The request to create database should follow the databaseaccount read request immediately
        messages_request = self.mock_handler_diagnostic.messages[4]
        messages_response = self.mock_handler_diagnostic.messages[5]
        elapsed_time = messages_response.duration
        assert "dbs" == messages_request.resource_type
        assert messages_request.verb == "POST"
        assert 201 == messages_response.status_code
        assert messages_request.operation_type == "Create"
        assert elapsed_time is not None
        assert "Response headers" in messages_response.message

        self.mock_handler_diagnostic.reset()
        # now test in case of an error
        try:
            await self.client_diagnostic.create_database(id=database_id)
        except:
            pass
        assert all(m.levelname == 'INFO' for m in self.mock_handler_diagnostic.messages)
        messages_request = self.mock_handler_diagnostic.messages[0]
        messages_response = self.mock_handler_diagnostic.messages[1]
        elapsed_time = messages_response.duration
        assert "dbs" == messages_request.resource_type
        assert messages_request.operation_type == "Create"
        assert 'Request headers:' in messages_request.msg
        assert 'A body is sent with the request' in messages_request.msg
        assert messages_response.status_code == 409
        assert elapsed_time is not None
        assert "Response headers" in messages_response.msg

        # delete database
        await self.client_diagnostic.delete_database(database_id)

        self.mock_handler_diagnostic.reset()
        self.logger.removeHandler(self.mock_handler_diagnostic)

    async def test_filtered_diagnostics_logging_policy_async(self):
        self.logger.addHandler(self.mock_handler_filtered_diagnostic)
        # Create a client with the filtered diagnostics logging policy
        self.client_filtered_diagnostic = cosmos_client.CosmosClient(self.host, self.masterKey,
                                                                     read_consistency_strategy="Session",
                                                                     logger=self.logger,
                                                                     enable_diagnostics_logging=True)
        # Test if we can log errors with the filtered diagnostics logger
        database_id = test_config.unique_database_id("logging")
        container_id = "diagnostics_container_test_" + str(uuid.uuid4())
        await self.client_filtered_diagnostic.create_database(id=database_id)
        try:
            database = self.client_filtered_diagnostic.get_database_client(database_id)
            await database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
            container = database.get_container_client(container_id)
            # Setup can log errors too, such as a throttled request that was retried. Clear them so only
            # the read below is counted.
            self.mock_handler_filtered_diagnostic.reset()

            # Try to read an item that doesn't exist
            try:
                await container.read_item(item="nonexistent_item", partition_key="nonexistent_pk")
            except:
                pass

            # Assert that the filtered logger only captured the error. Item operations log one record each.
            error_log = self.mock_handler_filtered_diagnostic.messages[0]
            assert error_log.status_code == 404
            assert error_log.operation_type == "read_item"
            assert len(self.mock_handler_filtered_diagnostic.messages) == 1

            # Create the same item twice. Only the second create fails, so only it should be logged.
            item = {"id": str(uuid.uuid4()), "pk": "pk"}
            await container.create_item(body=item)
            # The first create can log errors too, such as a throttled request that was retried.
            # Clear them so only the failing create below is counted.
            self.mock_handler_filtered_diagnostic.reset()
            with pytest.raises(CosmosHttpResponseError):
                await container.create_item(body=item)

            # Assert that the filtered logger captured the error
            error_log = self.mock_handler_filtered_diagnostic.messages[0]
            assert error_log.status_code == 409
            assert error_log.operation_type == "create_item"
            assert len(self.mock_handler_filtered_diagnostic.messages) == 1
        finally:
            await self.client_filtered_diagnostic.delete_database(database_id)
            self.mock_handler_filtered_diagnostic.reset()
            self.logger.removeHandler(self.mock_handler_filtered_diagnostic)

    async def test_client_settings_async(self):
        # Test data
        all_locations = [L1, L2]
        client_excluded_locations = [L1]
        multiple_write_locations = True

        # Client setup
        mock_handler = test_config.MockHandler()
        logger = create_logger("test_logger_client_settings", mock_handler)

        custom_transport = FaultInjectionTransportAsync()
        is_get_account_predicate = lambda r: FaultInjectionTransportAsync.predicate_is_database_account_call(r)
        emulator_as_multi_write_region_account_transformation = \
            lambda r, inner: FaultInjectionTransportAsync.transform_topology_mwr(
                first_region_name=L1,
                second_region_name=L2,
                inner=inner,
            )
        custom_transport.add_response_transformation(
            is_get_account_predicate,
            emulator_as_multi_write_region_account_transformation)

        initialized_objects = await TestFaultInjectionTransportAsync.setup_method_with_custom_transport(
            custom_transport,
            default_endpoint=CONFIG.host,
            key=CONFIG.masterKey,
            database_id=CONFIG.TEST_DATABASE_ID,
            container_id=CONFIG.TEST_SINGLE_PARTITION_CONTAINER_ID,
            custom_logger=logger,
            preferred_locations=all_locations,
            excluded_locations=client_excluded_locations,
            multiple_write_locations=multiple_write_locations
        )
        mock_handler.reset()

        # Read the container. Its request log includes the client settings.
        container = initialized_objects["col"]
        await container.read()

        # Verify endpoint locations
        messages_split = mock_handler.messages[1].message.split("\n")
        for message in messages_split:
            if "Preferred Regions:" in message:
                locations = get_locations_list(message)
                assert all_locations == locations
            elif "Excluded Regions:" in message:
                locations = get_locations_list(message)
                assert client_excluded_locations == locations
            elif "Account Read Regions:" in message:
                locations = get_locations_list(message)
                assert all_locations == locations
            elif "Account Write Regions:" in message:
                locations = get_locations_list(message)
                assert all_locations == locations
        await initialized_objects["client"].close()

    @pytest.mark.skip(reason=_ACTIVITY_ID_LOG_SKIP)
    async def test_activity_id_logging_policy_async(self):
        # Create a mock handler and logger for the new client
        self.logger.addHandler(self.mock_handler_activity_id)

        # Create a new client with the logger and enable diagnostics logging
        self.client_activity_id = cosmos_client.CosmosClient(
            self.host,
            self.masterKey,
            read_consistency_strategy="Session",
            logger=self.logger,
            enable_diagnostics_logging=True
        )
        # Generate a custom activity ID
        custom_activity_id = str(uuid.uuid4())

        # Create a database and container for the test
        database_id = test_config.unique_database_id("logging-activity-id")
        container_id = "container_test_activity_id_" + str(uuid.uuid4())
        try:

            database = await self.client_activity_id.create_database(id=database_id)
            container = await database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))

            # Reset the mock handler to clear previous messages
            self.mock_handler_activity_id.reset()

            # Upsert an item and verify the request and response activity IDs match
            item_id = str(uuid.uuid4())
            item_body = {"id": item_id, "pk": item_id}
            await container.upsert_item(body=item_body)

            # Verify that the request activity ID matches the response activity ID
            log_record_request = self.mock_handler_activity_id.messages[0]
            log_record_response = self.mock_handler_activity_id.messages[1]
            assert log_record_request.activity_id == log_record_response.activity_id

            # Upsert another item with the custom activity ID in the initial headers
            headers = {"x-ms-activity-id": custom_activity_id}
            item_id_2 = str(uuid.uuid4())
            item_body_2 = {"id": item_id_2, "pk": item_id_2}
            await container.upsert_item(body=item_body_2, initial_headers=headers)

            # Verify that the custom activity ID does not match the request activity ID from the log record
            log_record_request_2 = self.mock_handler_activity_id.messages[2]
            assert log_record_request_2.activity_id != custom_activity_id

        finally:
            # Clean up by deleting the database
            await self.client_activity_id.delete_database(database_id)
            self.mock_handler_activity_id.reset()
            self.logger.removeHandler(self.mock_handler_activity_id)

    async def test_logging_exceptions_with_no_response_async(self):
        # Create a mock handler and logger for capturing logs
        mock_handler = test_config.MockHandler()
        logger = create_logger("test_logger_fault_injection_async", mock_handler)

        # Set up FaultInjectionTransportAsync to fail reads of the test container with a 502 error.
        # Item operations do not use the custom transport, so the test reads the container instead.
        container_id = CONFIG.TEST_SINGLE_PARTITION_CONTAINER_ID
        custom_transport = FaultInjectionTransportAsync()
        predicate = lambda r: (
            FaultInjectionTransportAsync.predicate_is_resource_type(r, "colls")
            and FaultInjectionTransportAsync.predicate_is_operation_type(r, "Read")
            and container_id in r.url)
        custom_transport.add_fault(predicate, lambda r: FaultInjectionTransportAsync.error_after_delay(
            1000,
            CosmosHttpResponseError(
                status_code=502,
                message="Some random reverse proxy error.")))

        # Initialize the client with the custom transport and logger
        initialized_objects = await TestFaultInjectionTransportAsync.setup_method_with_custom_transport(
            custom_transport,
            default_endpoint=CONFIG.host,
            key=CONFIG.masterKey,
            database_id=CONFIG.TEST_DATABASE_ID,
            container_id=container_id,
            preferred_locations=[L1, L2],
            excluded_locations=[],
            multiple_write_locations=True,
            custom_logger=logger
        )
        mock_handler.reset()

        # Read the container, which should trigger the injected 502 error
        container = initialized_objects["col"]
        try:
            await container.read()
            pytest.fail("Expected exception not thrown")
        except CosmosHttpResponseError as cosmosError:
            # Verify that the logger captured the 502 error and was called from on_exception
            assert any(m.status_code == 502 and "on_exception" in m.funcName for m in mock_handler.messages)
        finally:
            # Clean up by closing the client
            mock_handler.reset()
            logger.removeHandler(mock_handler)
            await initialized_objects["client"].close()

    async def test_hierarchical_logger_with_filter_async(self):
        # Create a root logger with a mock handler and a filter for status codes above 400
        root_mock_handler = test_config.MockHandler()
        root_mock_handler.addFilter(FilterStatusCode())
        root_logger = create_logger("rootLogger", root_mock_handler)

        # Create child loggers
        root_logger_child = logging.getLogger("rootLogger.child")
        root_logger_grandchild = logging.getLogger("rootLogger.child.grandchild")

        # Use the grandchild logger for the Cosmos client
        self.client_grandchild_logger = cosmos_client.CosmosClient(
            self.host,
            self.masterKey,
            read_consistency_strategy="Session",
            logger=root_logger_grandchild,
            enable_diagnostics_logging=True
        )

        database_id = test_config.unique_database_id("logging-hierarchical")
        container_id = "container_test_hierarchical_logger_" + str(uuid.uuid4())
        database = await self.client_grandchild_logger.create_database(id=database_id)
        try:
            container = await database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
            # Setup can log errors too, such as a throttled request that was retried. Clear them so only
            # the read below is counted.
            root_mock_handler.reset()

            # Attempt to read a nonexistent item
            try:
                await container.read_item(item="nonexistent_item", partition_key="nonexistent_pk")
            except:
                pass

            # Verify that the error was logged by the root logger's mock handler. Item reads log one record each.
            assert len(root_mock_handler.messages) == 1
            log_record = root_mock_handler.messages[0]
            assert hasattr(log_record, "status_code")
            assert log_record.status_code == 404
            assert log_record.name == "rootLogger.child.grandchild"
            assert not bool(root_logger_grandchild.filters)
            assert not bool(root_logger_child.filters)
            assert bool(root_mock_handler.filters)
        finally:
            await self.client_grandchild_logger.delete_database(database_id)
            root_mock_handler.reset()
            root_logger_grandchild.removeHandler(root_mock_handler)


if __name__ == "__main__":
    unittest.main()
