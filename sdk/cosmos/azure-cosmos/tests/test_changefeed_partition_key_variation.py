# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
from unittest.mock import Mock, call
import uuid
import pytest

import azure.cosmos.cosmos_client as cosmos_client
import test_config
from azure.cosmos.partition_key import PartitionKey, _get_partition_key_from_partition_key_definition
from azure.cosmos.container import _get_epk_range_for_partition_key
from azure.core.exceptions import ServiceResponseError
from azure.cosmos.exceptions import CosmosResourceExistsError


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("first_create_landed", [True, False])
def test_fixture_create_recovers_after_transport_timeout(monkeypatch, first_create_landed):
    monkeypatch.setattr(test_config, "_CHANGE_FEED_RETRY_DELAYS", (0, 0.001))
    item = {"id": "1", "pk": "a"}
    container = Mock()
    timeout = ServiceResponseError("Request failed: 503/20003 (TransportGenerated503): operation timed out")
    container.create_item.side_effect = [timeout, CosmosResourceExistsError() if first_create_landed else item]
    container.read_item.side_effect = lambda *args, **kwargs: container.create_item.call_args_list[0].kwargs["body"]

    result = test_config.create_change_feed_test_item(container, item, "a")
    sent = container.create_item.call_args_list[0].kwargs["body"]
    assert result == (sent if first_create_landed else item)
    assert container.create_item.call_args_list == [call(body=sent), call(body=sent)]
    if first_create_landed:
        container.read_item.assert_called_once_with("1", partition_key="a")
    else:
        container.read_item.assert_not_called()


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("difference", [{}, {"fixtureCreateId": "another-create"}, {"value": "different"}])
def test_fixture_create_checks_conflict_on_first_response(difference):
    container = Mock()
    item = {"id": "1", "pk": "a", "value": "expected"}
    container.create_item.side_effect = CosmosResourceExistsError()
    container.read_item.side_effect = lambda *args, **kwargs: {
        **container.create_item.call_args.kwargs["body"], "_etag": "etag", **difference
    }

    if difference:
        with pytest.raises(CosmosResourceExistsError):
            test_config.create_change_feed_test_item(container, item, "a")
    else:
        stored = test_config.create_change_feed_test_item(container, item, "a")
        assert stored["_etag"] == "etag"

    assert "fixtureCreateId" not in item
    container.create_item.assert_called_once()
    container.read_item.assert_called_once_with("1", partition_key="a")


@pytest.mark.cosmosEmulator
def test_fixture_create_propagates_other_transport_errors():
    container = Mock()
    error = ServiceResponseError("Request failed: 503/20003 (TransportGenerated503): connection reset")
    container.create_item.side_effect = error
    with pytest.raises(ServiceResponseError) as raised:
        test_config.create_change_feed_test_item(container, {"id": "1"}, "a")
    assert raised.value is error
    container.create_item.assert_called_once()


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestChangeFeedPKVariation(unittest.TestCase):
    """Test change feed with different partition key variations."""

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    connectionPolicy = configs.connectionPolicy
    client: cosmos_client.CosmosClient = None
    # Items for Hash V1 partition key
    single_hash_items = [
                        {"id": str(i), "pk": f"short_string"} for i in range(1, 101)
                    ] + [
                        {"id": str(i), "pk": f"long_string_" + "a" * 251} for i in range(101, 201)
                    ] + [
                        {"id": str(i), "pk": 1000} for i in range(201, 301)
                    ] + [
                        {"id": str(i), "pk": 1000 * 1.1111} for i in range(301, 401)
                    ] + [
                        {"id": str(i), "pk": True} for i in range(401, 501)
                    ]

    # Items for Hierarchical Partition Keys
    hpk_items = [
                    {"id": str(i), "pk1": "level1_", "pk2": "level2_"} for i in range(1, 101)
                ] + [
                    {"id": str(i), "pk1": "level1_", "pk2": f"level2_long__" + "c" * 101} for i in range(101, 201)
                ] + [
                    {"id": str(i), "pk1": 10, "pk2": 1000} for i in range(201, 301)
                ] + [
                    {"id": str(i), "pk1": 10 * 1.1, "pk2": 10 * 2.2} for i in range(301, 401)
                ] + [
                        {"id": str(i), "pk1": True, 'pk2': False} for i in range(401, 501)
                    ]

    test_data_hash = [
        {
            "version": 1,
            "expected_epk": (
                "05C1DD5D8149640862636465666768696A6B6C6D6E6F70717273747576"
                "7778797A7B62636465666768696A6B6C6D6E6F70717273747576777879"
                "7A7B62636465666768696A6B6C6D6E6F707172737475767778797A7B62636465666768696A6B6C6D6E6F707172737475767700"
            ),
        },
        {
            "version": 2,
            "expected_epk": (
                "2032D236DA8678BFB900E866D7EBCE76"
            ),
        },
    ]

    @classmethod
    def setUpClass(cls):
        cls.config = test_config.TestConfig()
        if (cls.config.masterKey == '[YOUR_KEY_HERE]' or
                cls.config.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        # Key-auth setup client is used for container lifecycle (control-plane) in this test.
        cls.key_client = cosmos_client.CosmosClient(cls.config.host, cls.config.masterKey)
        cls.key_db = cls.key_client.get_database_client(cls.config.TEST_DATABASE_ID)
        # AAD (or key) client for data-plane operations
        cls.client = test_config.TestConfig.create_data_client()
        cls.db = cls.client.get_database_client(cls.config.TEST_DATABASE_ID)

    def create_container(self, container_id, partition_key, version=None, throughput=None):
        """Helper to create a container and return a data-plane proxy."""
        # Container creation is control-plane and uses key_db.
        if isinstance(partition_key, list):
            pk_definition = PartitionKey(path=partition_key, kind='MultiHash')
        else:
            pk_definition = PartitionKey(path=partition_key, kind='Hash', version=version)
        if throughput:
            self.key_db.create_container(id=container_id, partition_key=pk_definition, offer_throughput=throughput)
        else:
            self.key_db.create_container(id=container_id, partition_key=pk_definition)
        return self.db.get_container_client(container_id)

    def insert_items(self, container, items):
        """Helper to insert items into a container."""
        for item in items:
            partition_key = item["pk"] if "pk" in item else [item["pk1"], item["pk2"]]
            test_config.create_change_feed_test_item(container, item, partition_key)

    def validate_changefeed(self, container):
        """Helper to validate changefeed results."""
        partition_keys = ["short_string", "long_string_" + "a" * 251, 1000, 1000 * 1.1111, True]
        for pk in partition_keys:
            changefeed = container.query_items_change_feed(is_start_from_beginning=True, partition_key=pk)
            changefeed_items = [item for item in changefeed]

            # Perform a regular query
            regular_query = container.query_items(query="SELECT * FROM c", partition_key=pk)
            regular_query_items = [item for item in regular_query]

            # Compare the number of documents returned
            assert len(changefeed_items) == len(regular_query_items), (
                f"Mismatch in document count for partition key {pk}: Changefeed returned {len(changefeed_items)} items,"
                f"while regular query returned {len(regular_query_items)} items."
            )

    def validate_changefeed_hpk(self, container):
        """Helper to validate changefeed results for hierarchical partition keys."""
        partition_keys = [
            ["level1_", "level2_"],
            ["level1_", "level2_long__" + "c" * 101],
            [10, 1000],
            [10 * 1.1, 10 * 2.2],
            [True, False]
        ]
        for pk in partition_keys:
            # Perform a change feed query
            changefeed = container.query_items_change_feed(is_start_from_beginning=True, partition_key=pk)
            changefeed_items = [item for item in changefeed]

            # Perform a regular query
            regular_query = container.query_items(query="SELECT * FROM c", partition_key=pk)
            regular_query_items = [item for item in regular_query]

            # Compare the number of documents returned
            assert len(changefeed_items) == len(regular_query_items), (
                f"Mismatch in document count for partition key {pk}: Changefeed returned {len(changefeed_items)} items,"
                f"while regular query returned {len(regular_query_items)} items."
            )

    def test_partition_key_hashing(self):
        """Test effective partition key string generation for different hash versions."""
        for hash_data in self.test_data_hash:
            version = hash_data["version"]
            expected_epk = hash_data["expected_epk"]
            part_k = ("abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyzabcdefghij"
                      "klmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz")
            partition_key = PartitionKey(
                path="/field1",
                kind="Hash",
                version=version
            )
            epk_str = partition_key._get_effective_partition_key_string(part_k)
            assert epk_str.upper() == expected_epk

    def test_hash_v1_partition_key(self):
        """Test changefeed with Hash V1 partition key."""
        container_id = f"container_test_hash_V1_{uuid.uuid4()}"
        container = self.create_container(container_id, "/pk", version=1)
        items = self.single_hash_items
        self.insert_items(container, items)
        self.validate_changefeed(container)
        self.key_db.delete_container(container_id)

    def test_hash_v2_partition_key(self):
        """Test changefeed with Hash V2 partition key."""
        container_id = f"container_test_hash_V2_{uuid.uuid4()}"
        container = self.create_container(container_id, "/pk", version=2)
        items = self.single_hash_items
        self.insert_items(container, items)
        self.validate_changefeed(container)
        self.key_db.delete_container(container_id)

    def test_hpk_partition_key(self):
        """Test changefeed with hierarchical partition key."""
        container_id = f"container_test_hpk_{uuid.uuid4()}"
        container = self.create_container(container_id, ["/pk1", "/pk2"])
        items = self.hpk_items
        self.insert_items(container, items)
        self.validate_changefeed_hpk(container)
        self.key_db.delete_container(container_id)

    def test_multiple_physical_partitions(self):
        """Test change feed with a container having multiple physical partitions."""
        # Test for Hash V1 partition key
        container_id_v1 = f"container_test_multiple_partitions_hash_v1_{uuid.uuid4()}"
        throughput = 12000
        container_v1 = self.create_container(container_id_v1, "/pk", version=1, throughput=throughput)

        feed_ranges_v1 = container_v1.read_feed_ranges()
        feed_ranges_v1 = [feed_range for feed_range in feed_ranges_v1]
        assert len(feed_ranges_v1) > 1, "Hash V1 container does not have multiple physical partitions."

        self.insert_items(container_v1, self.single_hash_items)
        self.validate_changefeed(container_v1)
        self.key_db.delete_container(container_id_v1)

        # Test for Hash V2 partition key
        container_id_v2 = f"container_test_multiple_partitions_hash_v2_{uuid.uuid4()}"
        container_v2 = self.create_container(container_id_v2, "/pk", version=2, throughput=throughput)

        feed_ranges_v2 = container_v2.read_feed_ranges()
        feed_ranges_v2 = [feed_range for feed_range in feed_ranges_v2]
        assert len(feed_ranges_v2) > 1, "Hash V2 container does not have multiple physical partitions."

        self.insert_items(container_v2, self.single_hash_items)
        self.validate_changefeed(container_v2)
        self.key_db.delete_container(container_id_v2)

        # Test for Hierarchical Partition Keys (HPK)
        container_id_hpk = f"container_test_multiple_partitions_hpk_{uuid.uuid4()}"
        container_hpk = self.create_container(container_id_hpk, ["/pk1", "/pk2"], throughput=throughput)

        feed_ranges_hpk = container_hpk.read_feed_ranges()
        feed_ranges_hpk = [feed_range for feed_range in feed_ranges_hpk]
        assert len(feed_ranges_hpk) > 1, "HPK container does not have multiple physical partitions."

        self.insert_items(container_hpk, self.hpk_items)
        self.validate_changefeed_hpk(container_hpk)
        self.key_db.delete_container(container_id_hpk)

    def test_partition_key_version_1_properties(self):
        """Test container with version 1 partition key definition and validate properties."""
        container_id = f"container_test_pk_version_1_properties_{uuid.uuid4()}"
        pk = PartitionKey(path="/pk", kind="Hash", version=1)
        # Control-plane container creation uses key_db.
        self.key_db.create_container(id=container_id, partition_key=pk)
        container = self.db.get_container_client(container_id)
        original_get_properties = container._get_properties

        # Simulate the version key not being in the definition

        def _get_properties_override(**kwargs):
            properties = original_get_properties()
            partition_key = properties["partitionKey"]
            partition_key.pop("version", None)  # Remove version key for validation
            return {**properties, "partitionKey": partition_key}

        container._get_properties = _get_properties_override

        try:
            # Get container properties and validate partition key definition
            container_properties = container._get_properties()
            partition_key_definition = container_properties["partitionKey"]
            # Ensure the version key is not included in the definition
            assert "version" not in partition_key_definition, ("Version key should not be included "
                                                               "in the partition key definition.")

            # Create a PartitionKey instance from the definition and validate
            partition_key_instance = _get_partition_key_from_partition_key_definition(partition_key_definition)
            assert partition_key_instance.kind == "Hash", "Partition key kind mismatch."
            assert partition_key_instance.version == 1, "Partition key version mismatch."

            # Upsert items and validate _get_epk_range_for_partition_key
            items = [
                {"id": "1", "pk": "value1"},
                {"id": "2", "pk": "value2"},
                {"id": "3", "pk": "value3"}
            ]
            self.insert_items(container, items)

            for item in items:
                try:
                    epk_range = _get_epk_range_for_partition_key(container_properties, item["pk"])
                    assert epk_range is not None, f"EPK range should not be None for partition key {item['pk']}."
                except Exception as e:
                    assert False, f"Failed to get EPK range for partition key {item['pk']}: {str(e)}"

            # Query the change feed and validate the results
            change_feed = container.query_items_change_feed(is_start_from_beginning=True)
            change_feed_items = [item for item in change_feed]
            assert len(change_feed_items) == len(items), (
                f"Mismatch in document count: Change feed returned {len(change_feed_items)} items, "
                f"while {len(items)} items were created."
            )
            for index, item in enumerate(items):
                assert item['id'] == change_feed_items[index]['id'], f"Item {item} not found in change feed results."

        finally:
            container._get_properties = original_get_properties
            self.key_db.delete_container(container_id)


if __name__ == "__main__":
    unittest.main()
