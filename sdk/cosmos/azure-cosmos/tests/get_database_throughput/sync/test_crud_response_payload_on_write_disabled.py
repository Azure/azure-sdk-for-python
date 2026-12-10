# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""End-to-end test.
"""

import json
import logging
import os.path
import time
import unittest
import uuid

import pytest
import requests
from azure.core import MatchConditions
from azure.core.exceptions import ServiceRequestError
from azure.core.pipeline.transport import RequestsTransport, RequestsTransportResponse
from typing import Any, Dict, Optional

import azure.cosmos._base as base
import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.documents as documents
import azure.cosmos.exceptions as exceptions
import test_config
from _priority_contract import assert_priority_contract
from azure.cosmos.http_constants import HttpHeaders, StatusCodes
from azure.cosmos.partition_key import PartitionKey

# Tests that exercise Cosmos endpoints unsupported under AAD/RBAC
# (server-side scripts: sprocs/triggers/UDFs; users; permissions) are skipped
# automatically when the data-plane lane is configured for AAD.
# Stored procedure EXECUTE is currently also skipped under AAD in this class.
# TODO: re-enable these under AAD once the service exposes RBAC actions for these APIs.
_skip_under_aad = pytest.mark.skipif(
    test_config.TestConfig.data_auth_mode == 'aad',
    reason="server-side scripts CRUD / users / permissions are not authorized via AAD/RBAC "
           "data plane today (403). See https://aka.ms/cosmos-native-rbac.",
)


class CosmosResponseHeaderEnvelope:
    def __init__(self):
        self.headers: Optional[Dict[str, Any]] = None
    
    def capture_response_headers(self, headers: Dict[str, Any], response: Dict[str, Any]):
        self.headers = headers

class TimeoutTransport(RequestsTransport):

    def __init__(self, response):
        self._response = response
        super(TimeoutTransport, self).__init__()

    def send(self, *args, **kwargs):
        if kwargs.pop("passthrough", False):
            return super(TimeoutTransport, self).send(*args, **kwargs)

        time.sleep(5)
        if isinstance(self._response, Exception):
            raise self._response
        output = requests.Response()
        output.status_code = self._response
        response = RequestsTransportResponse(None, output)
        return response


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestCRUDOperationsResponsePayloadOnWriteDisabled(unittest.TestCase):
    """Python CRUD Tests.
    """

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    connectionPolicy = configs.connectionPolicy
    # AAD migration notes (Batch 24):
    #   `client` -> AAD data-plane client (constructed via TestConfig.create_data_client),
    #              also carries `no_response_on_write=True` for behavioral parity with the
    #              original test scope.
    #   `key_client` -> key-auth client used for every control-plane operation
    #              (database/container CRUD, throughput / offer ops, account metadata).
    # Tests routed through both clients still exercise the SDK's no_response_on_write
    # behavior on each path while gaining real AAD data-plane coverage.
    client: cosmos_client.CosmosClient = None
    key_client: cosmos_client.CosmosClient = None
    key_databaseForTest = None

    def __AssertHTTPFailureWithStatus(self, status_code, func, *args, **kwargs):
        """Assert HTTP failure with status.

        :Parameters:
            - `status_code`: int
            - `func`: function
        """
        try:
            func(*args, **kwargs)
            self.assertFalse(True, 'function should fail.')
        except exceptions.CosmosHttpResponseError as inst:
            self.assertEqual(inst.status_code, status_code)

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        # Key-auth client for all control-plane operations (DB / container CRUD,
        # throughput, account metadata). `no_response_on_write=True` is preserved on
        # both clients so the SDK feature under test (response-payload suppression on
        # write) is validated on both auth paths.
        cls.key_client = cosmos_client.CosmosClient(
            cls.host, cls.masterKey, no_response_on_write=True)
        cls.key_databaseForTest = cls.key_client.get_database_client(
            cls.configs.TEST_DATABASE_ID)
        # Data-plane client honoring COSMOS_TEST_DATA_AUTH_MODE (AAD when set).
        cls.client = test_config.TestConfig.create_data_client(no_response_on_write=True)
        cls.databaseForTest = cls.client.get_database_client(cls.configs.TEST_DATABASE_ID)
        cls.logger = logging.getLogger("DisableResponseOnWriteTestLogger")
        cls.logger.setLevel(logging.DEBUG)

    def setUp(self):
        self._tracked_container_ids = []
        self._original_create_container = self.key_databaseForTest.create_container

        def _tracked_create_container(*args, **kwargs):
            container = self._original_create_container(*args, **kwargs)
            self._tracked_container_ids.append(container.id)
            return container

        self.key_databaseForTest.create_container = _tracked_create_container

    def tearDown(self):
        self.key_databaseForTest.create_container = self._original_create_container

        for container_id in reversed(self._tracked_container_ids):
            try:
                self.key_databaseForTest.delete_container(container_id)
            except exceptions.CosmosHttpResponseError as exc:
                if exc.status_code != StatusCodes.NOT_FOUND:
                    raise


    def test_database_crud(self):
        database_id = test_config.unique_database_id()
        created_db = self.key_client.create_database(database_id)
        self.assertEqual(created_db.id, database_id)
        # Read databases after creation.
        databases = list(self.key_client.query_databases({
            'query': 'SELECT * FROM root r WHERE r.id=@id',
            'parameters': [
                {'name': '@id', 'value': database_id}
            ]
        }))
        self.assertTrue(databases, 'number of results for the query should be > 0')

        # read database.
        self.key_client.get_database_client(created_db.id).read()

        # delete database.
        self.key_client.delete_database(created_db.id)
        # read database after deletion
        read_db = self.key_client.get_database_client(created_db.id)
        self.__AssertHTTPFailureWithStatus(StatusCodes.NOT_FOUND,
                                           read_db.read)

        database_proxy = self.key_client.create_database_if_not_exists(id=database_id, offer_throughput=5000)
        self.assertEqual(database_id, database_proxy.id)
        self.assertEqual(5000, database_proxy.get_throughput().offer_throughput)

        database_proxy = self.key_client.create_database_if_not_exists(id=database_id, offer_throughput=6000)
        self.assertEqual(database_id, database_proxy.id)
        self.assertEqual(5000, database_proxy.get_throughput().offer_throughput)

        self.key_client.delete_database(database_id)

    def test_database_level_offer_throughput(self):
        # Create a database with throughput
        offer_throughput = 1000
        database_id = test_config.unique_database_id()
        created_db = self.key_client.create_database(
            id=database_id,
            offer_throughput=offer_throughput
        )
        self.assertEqual(created_db.id, database_id)

        # Verify offer throughput for database
        offer = created_db.get_throughput()
        self.assertEqual(offer.offer_throughput, offer_throughput)

        # Update database offer throughput
        new_offer_throughput = 2000
        offer = created_db.replace_throughput(new_offer_throughput)
        self.assertEqual(offer.offer_throughput, new_offer_throughput)
        self.key_client.delete_database(created_db.id)


    def _check_default_indexing_policy_paths(self, indexing_policy):
        def __get_first(array):
            if array:
                return array[0]
            else:
                return None

        # '/_etag' is present in excluded paths by default
        self.assertEqual(1, len(indexing_policy['excludedPaths']))
        # included paths should be 1: '/'.
        self.assertEqual(1, len(indexing_policy['includedPaths']))

        root_included_path = __get_first([included_path for included_path in indexing_policy['includedPaths']
                                          if included_path['path'] == '/*'])
        self.assertFalse(root_included_path.get('indexes'))


    def __ValidateOfferResponseBody(self, offer, expected_coll_link, expected_offer_type):
        # type: (Offer, str, Any) -> None
        self.assertIsNotNone(offer.properties['id'], 'Id cannot be null.')
        self.assertIsNotNone(offer.properties.get('_rid'), 'Resource Id (Rid) cannot be null.')
        self.assertIsNotNone(offer.properties.get('_self'), 'Self Link cannot be null.')
        self.assertIsNotNone(offer.properties.get('resource'), 'Resource Link cannot be null.')
        self.assertTrue(offer.properties['_self'].find(offer.properties['id']) != -1,
                        'Offer id not contained in offer self link.')
        self.assertEqual(expected_coll_link.strip('/'), offer.properties['resource'].strip('/'))
        if (expected_offer_type):
            self.assertEqual(expected_offer_type, offer.properties.get('offerType'))


if __name__ == '__main__':
    try:
        unittest.main()
    except SystemExit as inst:
        if inst.args[0] is True:  # raised by sys.exit(True) when tests failed
            raise
