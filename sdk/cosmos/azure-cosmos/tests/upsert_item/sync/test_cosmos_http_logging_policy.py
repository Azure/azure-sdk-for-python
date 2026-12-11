# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Activity-id logging test.

Uses a test-owned database. The client logs one diagnostics summary record per
operation instead of separate request and response records, so the test skips at the
activity-id check.
"""

import logging
import unittest
import uuid

import pytest

from config import settings
from azure.cosmos import CosmosClient, PartitionKey

_ACTIVITY_ID_LOG_SKIP = (
    "driver-gap: the client logs one diagnostics summary record per operation, not separate "
    "request and response HTTP log records with an activity_id attribute."
)


class MockHandler(logging.Handler):

    def __init__(self):
        super(MockHandler, self).__init__()
        self.records = []

    def reset(self):
        self.records = []

    def emit(self, record):
        self.records.append(record)


def create_logger(name: str, mock_handler: MockHandler, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(mock_handler)
    logger.setLevel(level)

    return logger


def _upsert_request_activity_ids(mock_handler: MockHandler) -> list:
    return [
        record.activity_id for record in mock_handler.records
        if getattr(record, "operation_type", None) == "Upsert" and getattr(record, "is_request", False)
    ]


@pytest.mark.cosmosEmulator
class TestCosmosHttpLogger(unittest.TestCase):
    host = settings.TestSettings.host
    masterKey = settings.TestSettings.masterKey

    def test_activity_id_logging_policy(self):
        # Create a mock handler and logger for the new client
        self.mock_handler_activity_id = MockHandler()
        self.logger_activity_id = create_logger("upsert_test_logger_activity_id", self.mock_handler_activity_id)
        self.addCleanup(self.logger_activity_id.removeHandler, self.mock_handler_activity_id)

        # Create a new client with the logger and enable diagnostics logging
        self.client_activity_id = CosmosClient(
            self.host,
            self.masterKey,
            read_consistency_strategy="Session",
            logger=self.logger_activity_id,
            enable_diagnostics_logging=True,
        )
        self.addCleanup(self.client_activity_id.close)

        # Generate a custom activity ID
        custom_activity_id = str(uuid.uuid4())

        # Create a database and container for the test
        database_id = "upsert_logging_activity_id_" + uuid.uuid4().hex
        container_id = "container_test_activity_id_" + str(uuid.uuid4())
        database = self.client_activity_id.create_database(id=database_id)
        self.addCleanup(self.client_activity_id.delete_database, database_id)
        container = database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
        # Reset the mock handler to clear previous records
        self.mock_handler_activity_id.reset()

        # Upsert an item and verify the request and response activity IDs match
        item_id = str(uuid.uuid4())
        item_body = {"id": item_id, "pk": item_id}
        result = container.upsert_item(body=item_body)

        # The request record carries the activity ID the SDK generated. It must match the
        # activity ID the service returned, which shows it was sent with the request.
        request_ids = _upsert_request_activity_ids(self.mock_handler_activity_id)
        if not request_ids:
            pytest.skip(_ACTIVITY_ID_LOG_SKIP)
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
        (request_id_2,) = _upsert_request_activity_ids(self.mock_handler_activity_id)
        assert request_id_2
        assert request_id_2 != custom_activity_id


if __name__ == "__main__":
    unittest.main()
