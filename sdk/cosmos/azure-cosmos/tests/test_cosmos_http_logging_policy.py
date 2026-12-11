# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Tests for the CosmosHttpLoggingPolicy."""
import logging
import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
from azure.cosmos import PartitionKey
from azure.cosmos.exceptions import CosmosHttpResponseError
import test_config



class FilterStatusCode(logging.Filter):
    def filter(self, record):
        if hasattr(record, 'status_code') and record.status_code >= 400:
            return True
        return False


def create_logger(name: str, mock_handler: test_config.MockHandler, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(mock_handler)
    logger.setLevel(level)

    return logger

_ACTIVITY_ID_LOG_SKIP = ("Item writes log one record per operation, so there is no separate request "
                        "and response record whose activity IDs can be compared.")


@pytest.mark.cosmosEmulator
class TestCosmosHttpLogger(unittest.TestCase):
    mock_handler_diagnostic = None
    mock_handler_default = None
    logger_diagnostic = None
    logger_default = None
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
        cls.mock_handler_default = test_config.MockHandler()
        cls.mock_handler_diagnostic = test_config.MockHandler()
        cls.mock_handler_filtered_diagnostic = test_config.MockHandler()

        # Add filter to the filtered diagnostics handler

        cls.mock_handler_filtered_diagnostic.addFilter(FilterStatusCode())
        cls.logger_default = create_logger("testloggerdefault", cls.mock_handler_default)
        cls.logger_diagnostic = create_logger("testloggerdiagnostic", cls.mock_handler_diagnostic)
        cls.logger_filtered_diagnostic = create_logger("testloggerfiltereddiagnostic",
                                                       cls.mock_handler_filtered_diagnostic)
        cls.client_default = cosmos_client.CosmosClient(cls.host, cls.masterKey,
                                                        read_consistency_strategy="Session",
                                                        connection_policy=cls.connectionPolicy,
                                                        logger=cls.logger_default)
        cls.client_diagnostic = cosmos_client.CosmosClient(cls.host, cls.masterKey,
                                                           read_consistency_strategy="Session",
                                                           connection_policy=cls.connectionPolicy,
                                                           logger=cls.logger_diagnostic,
                                                           enable_diagnostics_logging=True)
        cls.client_filtered_diagnostic = cosmos_client.CosmosClient(cls.host, cls.masterKey,
                                                                    read_consistency_strategy="Session",
                                                                    connection_policy=cls.connectionPolicy,
                                                                    logger=cls.logger_filtered_diagnostic,
                                                                    enable_diagnostics_logging=True)

        # Create a root logger with a mock handler and a filter for status codes above 400
        cls.root_mock_handler = test_config.MockHandler()
        cls.root_mock_handler.addFilter(FilterStatusCode())
        cls.root_logger = create_logger("rootLogger", cls.root_mock_handler)

        # Create child loggers
        cls.root_logger_child = logging.getLogger("rootLogger.child")
        cls.root_logger_grandchild = logging.getLogger("rootLogger.child.grandchild")

        # Use the grandchild logger for the Cosmos client
        cls.client_grandchild_logger = cosmos_client.CosmosClient(
            cls.host,
            cls.masterKey,
            read_consistency_strategy="Session",
            connection_policy=cls.connectionPolicy,
            logger=cls.root_logger_grandchild,
            enable_diagnostics_logging=True
        )

    def test_filtered_diagnostics_logging_policy(self):
        # Test if we can log errors with the filtered diagnostics logger
        database_id = test_config.unique_database_id("logging")
        container_id = "diagnostics_container_test_" + str(uuid.uuid4())
        self.client_filtered_diagnostic.create_database(id=database_id)
        try:
            database = self.client_filtered_diagnostic.get_database_client(database_id)
            database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
            container = database.get_container_client(container_id)
            # Setup can log errors too, such as a throttled request that was retried. Clear them so only
            # the read below is counted.
            self.mock_handler_filtered_diagnostic.reset()

            # Try to read an item that doesn't exist
            try:
                container.read_item(item="nonexistent_item", partition_key="nonexistent_pk")
            except:
                pass

            # Assert that the filtered logger only captured the error. Item operations log one record each.
            error_log = self.mock_handler_filtered_diagnostic.messages[0]
            assert error_log.status_code == 404
            assert error_log.operation_type == "read_item"
            assert len(self.mock_handler_filtered_diagnostic.messages) == 1

            # Create the same item twice. Only the second create fails, so only it should be logged.
            item = {"id": str(uuid.uuid4()), "pk": "pk"}
            container.create_item(body=item)
            # The first create can log errors too, such as a throttled request that was retried.
            # Clear them so only the failing create below is counted.
            self.mock_handler_filtered_diagnostic.reset()
            with pytest.raises(CosmosHttpResponseError):
                container.create_item(body=item)

            # Assert that the filtered logger captured the error
            error_log = self.mock_handler_filtered_diagnostic.messages[0]
            assert error_log.status_code == 409
            assert error_log.operation_type == "create_item"
            assert len(self.mock_handler_filtered_diagnostic.messages) == 1
        finally:
            self.client_filtered_diagnostic.delete_database(database_id)
            self.mock_handler_filtered_diagnostic.reset()

    @pytest.mark.skip(reason=_ACTIVITY_ID_LOG_SKIP)
    def test_activity_id_logging_policy(self):
        # Create a mock handler and logger for the new client
        self.mock_handler_activity_id = test_config.MockHandler()
        self.logger_activity_id = create_logger("test_logger_activity_id", self.mock_handler_activity_id)

        # Create a new client with the logger and enable diagnostics logging
        self.client_activity_id = cosmos_client.CosmosClient(
            self.host,
            self.masterKey,
            read_consistency_strategy="Session",
            connection_policy=self.connectionPolicy,
            logger=self.logger_activity_id,
            enable_diagnostics_logging=True
        )

        # Generate a custom activity ID
        custom_activity_id = str(uuid.uuid4())

        # Create a database and container for the test
        database_id = test_config.unique_database_id("logging-activity-id")
        container_id = "container_test_activity_id_" + str(uuid.uuid4())
        database = self.client_activity_id.create_database(id=database_id)
        self.addCleanup(self.client_activity_id.delete_database, database_id)
        container = database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
        # Reset the mock handler to clear previous messages
        self.mock_handler_activity_id.reset()

        # Upsert an item and verify the request and response activity IDs match
        item_id = str(uuid.uuid4())
        item_body = {"id": item_id, "pk": item_id}
        result = container.upsert_item(body=item_body)
        request_ids = [
            record.activity_id for record in self.mock_handler_activity_id.messages
            if getattr(record, "operation_type", None) == "Upsert" and record.is_request
        ]
        response_id = result.get_response_headers()["x-ms-activity-id"]
        assert response_id and response_id in request_ids

        # Upsert another item with the custom activity ID in the initial headers
        headers = {"x-ms-activity-id": custom_activity_id}
        item_id_2 = str(uuid.uuid4())
        item_body_2 = {"id": item_id_2, "pk": item_id_2}
        self.mock_handler_activity_id.reset()
        container.upsert_item(body=item_body_2, initial_headers=headers)

        # Verify that the custom activity ID does not match the request activity ID from the log record
        # Users should not be able to pass in their own activity ID.
        (log_record_request_2,) = [
            record for record in self.mock_handler_activity_id.messages
            if getattr(record, "operation_type", None) == "Upsert" and record.is_request
        ]
        assert log_record_request_2.activity_id
        assert log_record_request_2.activity_id != custom_activity_id

    def test_hierarchical_logger_with_filter(self):
        database_id = test_config.unique_database_id("logging-hierarchical")
        container_id = "container_test_hierarchical_logger_" + str(uuid.uuid4())
        database = self.client_grandchild_logger.create_database(id=database_id)
        try:
            container = database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
            # Setup can log errors too, such as a throttled request that was retried. Clear them so only
            # the read below is counted.
            self.root_mock_handler.reset()

            # Attempt to read a nonexistent item
            try:
                container.read_item(item="nonexistent_item", partition_key="nonexistent_pk")
            except:
                pass

            # Verify that the error was logged by the root logger's mock handler. Item reads log one record each.
            assert len(self.root_mock_handler.messages) == 1
            log_record = self.root_mock_handler.messages[0]
            assert hasattr(log_record, "status_code")
            assert log_record.status_code == 404
            assert log_record.name == "rootLogger.child.grandchild"
            assert not bool(self.root_logger_grandchild.filters)
            assert not bool(self.root_logger_child.filters)
            assert bool(self.root_mock_handler.filters)
        finally:
            self.client_grandchild_logger.delete_database(database_id)
            self.root_mock_handler.reset()

if __name__ == "__main__":
    unittest.main()
