# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import uuid

import pytest

from azure.cosmos import PartitionKey
from azure.cosmos.http_constants import HttpHeaders
from config.clients import create_data_client, create_setup_client


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
def test_session_token_with_space_in_container_name_rust():
    with create_setup_client() as setup, create_data_client() as client:
        db = setup.create_database("query_items_session_" + uuid.uuid4().hex)
        try:
            db.create_container("Container with space", PartitionKey("/pk"))
            container = client.get_database_client(db.id).get_container_client("Container with space")
            created = container.create_item({"id": "order", "pk": "customer"})
            token = created.get_response_headers()[HttpHeaders.SessionToken]
            assert token
            read = container.read_item("order", "customer")
            assert read.get_response_headers()[HttpHeaders.SessionToken] == token
            rows = container.query_items("SELECT * FROM c WHERE c.id = 'order'", partition_key="customer")
            assert [row["id"] for row in rows] == ["order"]
        finally:
            setup.delete_database(db.id)
