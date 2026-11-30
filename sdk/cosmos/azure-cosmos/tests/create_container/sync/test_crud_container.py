# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check the indexing policy the service fills in for a new container.

When a container is created with no indexing policy, or with only part of one,
the service fills in the rest. The filled-in policy decides which fields
queries can use without scanning every item, so it affects what queries cost.

Each test creates and deletes its own database.

Run with::

    pytest tests/create_container/sync/test_crud_container.py -v
"""

import unittest
import uuid

import pytest

import azure.cosmos.documents as documents
from azure.cosmos.partition_key import PartitionKey
from config.clients import create_setup_client
from create_container._setup import SyncCreationCase


@pytest.mark.cosmosLong
class TestCRUDContainerOperations(SyncCreationCase):

    def _create_client(self):
        return create_setup_client(_backend="rust")

    def setUp(self) -> None:
        super().setUp()
        self._default_policy_container_id = "default_policy_" + uuid.uuid4().hex[:8]
        self.databaseForTest.create_container(
            self._default_policy_container_id,
            PartitionKey(path="/id", kind="Hash"),
        )

    def _check_default_indexing_policy_paths(self, indexing_policy):
        # Source: tests/test_crud_container.py::TestCRUDContainerOperations._check_default_indexing_policy_paths
        def __get_first(array):
            if array:
                return array[0]
            else:
                return None

        # '/_etag' is present in excluded paths by default
        self.assertEqual(1, len(indexing_policy["excludedPaths"]))
        # There is exactly one included path: '/*'.
        self.assertEqual(1, len(indexing_policy["includedPaths"]))

        root_included_path = __get_first(
            [
                included_path
                for included_path in indexing_policy["includedPaths"]
                if included_path["path"] == "/*"
            ]
        )
        self.assertFalse(root_included_path.get("indexes"))

    def test_create_default_indexing_policy_rust(self):
        """Five ways of leaving the indexing policy incomplete all produce the same defaults.

        A customer can omit the indexing policy entirely, or supply a partial
        one. In every case the service is expected to fill in the rest, and the
        filled-in result must look identical no matter which shape went in.

        The five shapes: no policy at all, mode and ``automatic`` only, an
        empty dict, ``includedPaths`` carrying just a path, and included paths
        whose indexes leave out the precision.

        Each result is checked for exactly one excluded path (``/_etag``) and
        exactly one included path (``/*``) carrying no explicit indexes.
        """
        # Source: tests/test_crud_container.py::TestCRUDContainerOperations.test_create_default_indexing_policy
        db = self.databaseForTest

        # no indexing policy specified
        container = db.get_container_client(self._default_policy_container_id)

        container_properties = container.read()
        self._check_default_indexing_policy_paths(
            container_properties["indexingPolicy"]
        )

        # partial policy specified
        container = db.create_container(
            id="test_create_default_indexing_policy TestCreateDefaultPolicy01"
            + str(uuid.uuid4()),
            indexing_policy={
                "indexingMode": documents.IndexingMode.Consistent,
                "automatic": True,
            },
            partition_key=PartitionKey(path="/id", kind="Hash"),
        )
        container_properties = container.read()
        self._check_default_indexing_policy_paths(
            container_properties["indexingPolicy"]
        )
        db.delete_container(container=container)

        # default policy
        container = db.create_container(
            id="test_create_default_indexing_policy TestCreateDefaultPolicy03"
            + str(uuid.uuid4()),
            indexing_policy={},
            partition_key=PartitionKey(path="/id", kind="Hash"),
        )
        container_properties = container.read()
        self._check_default_indexing_policy_paths(
            container_properties["indexingPolicy"]
        )
        db.delete_container(container=container)

        # missing indexes
        container = db.create_container(
            id="test_create_default_indexing_policy TestCreateDefaultPolicy04"
            + str(uuid.uuid4()),
            indexing_policy={"includedPaths": [{"path": "/*"}]},
            partition_key=PartitionKey(path="/id", kind="Hash"),
        )
        container_properties = container.read()
        self._check_default_indexing_policy_paths(
            container_properties["indexingPolicy"]
        )
        db.delete_container(container=container)

        # missing precision
        container = db.create_container(
            id="test_create_default_indexing_policy TestCreateDefaultPolicy05"
            + str(uuid.uuid4()),
            indexing_policy={
                "includedPaths": [
                    {
                        "path": "/*",
                        "indexes": [
                            {
                                "kind": documents.IndexKind.Hash,
                                "dataType": documents.DataType.String,
                            },
                            {
                                "kind": documents.IndexKind.Range,
                                "dataType": documents.DataType.Number,
                            },
                        ],
                    }
                ]
            },
            partition_key=PartitionKey(path="/id", kind="Hash"),
        )
        container_properties = container.read()
        self._check_default_indexing_policy_paths(
            container_properties["indexingPolicy"]
        )
        db.delete_container(container=container)


if __name__ == "__main__":
    unittest.main()
