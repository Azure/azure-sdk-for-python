# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check that create_container sends a vector embedding policy with an embedding source
to the service unchanged. Runs without an account.
"""

import json
import unittest

from azure.cosmos import PartitionKey
from _resource_fixture import CONTAINER, ResourceCase

EMBEDDING_POLICY_WITH_SOURCE = {
    "vectorEmbeddings": [
        {
            "path": "/embedding",
            "dataType": "float32",
            "dimensions": 1536,
            "distanceFunction": "cosine",
            "embeddingSource": {
                "sourcePaths": ["/journal_title", "/title", "/toc_abstract", "/abstract", "/full_text"],
                "deploymentName": "text-embedding-3-small",
                "modelName": "text-embedding-3-small",
                "endpoint": "https://example.com",
                "authType": "ApiKey",
            },
        }
    ]
}


class TestVectorEmbeddingPolicyOffline(unittest.TestCase):

    def test_embedding_source_round_trips_through_create_container_definition(self):
        case = ResourceCase(False)
        case.reply(CONTAINER, status=201)

        case.database.create_container(
            id=CONTAINER["id"],
            partition_key=PartitionKey(path="/id"),
            vector_embedding_policy=EMBEDDING_POLICY_WITH_SOURCE,
        )

        (prepared, _), = case.requests
        sent_collection = json.loads(prepared.body_bytes)
        assert sent_collection["vectorEmbeddingPolicy"] == EMBEDDING_POLICY_WITH_SOURCE


if __name__ == "__main__":
    unittest.main()
