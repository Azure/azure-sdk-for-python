# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Live ``query_containers`` paging and continuation behavior."""
from __future__ import annotations

import os
import uuid
from unittest.mock import patch

import pytest

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.partition_key import PartitionKey
from common._operation_checks import assert_live_page_headers, run_operation

pytestmark = pytest.mark.cosmosEmulator

CONTAINER_COUNT = 3


def _data_client():
    return CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"])


def _ids(containers):
    return sorted(container["id"] for container in containers)


@pytest.fixture(scope="module")
def database_with_containers():
    client = _data_client()
    name = "query_containers_paging_" + uuid.uuid4().hex[:8]
    container_ids = []
    try:
        database = client.create_database(id=name)
        for index in range(CONTAINER_COUNT):
            container_id = "c{}".format(index)
            database.create_container(id=container_id, partition_key=PartitionKey(path="/pk", kind="Hash"))
            container_ids.append(container_id)
        yield name, container_ids
    finally:
        try:
            client.delete_database(name)
        except exceptions.CosmosResourceNotFoundError:
            pass
        finally:
            client.close()


@pytest.mark.parametrize("form", ["parameters", "dictionary"])
def test_parameters_changed_before_iteration(database_with_containers, form):
    """The service receives the parameter given to the call, not a later edit."""
    database_id, container_ids = database_with_containers
    with _data_client() as client:
        database = client.get_database_client(database_id)
        parameters = [{"name": "@id", "value": container_ids[0]}]
        sql = "SELECT * FROM c WHERE c.id = @id"
        query = {"query": sql, "parameters": parameters} if form == "dictionary" else sql
        kwargs = {"parameters": parameters} if form == "parameters" else {}

        def target():
            containers = database.query_containers(query, **kwargs)
            parameters[0]["value"] = container_ids[1]
            return list(containers)

        assert _ids(run_operation(client, target)) == [container_ids[0]]


def test_one_container_per_page_resumes_from_continuation_token(database_with_containers):
    """A parameterized query pages one container at a time and resumes from a token with no overlap or loss."""
    database_id, container_ids = database_with_containers
    client = _data_client()
    try:
        database = client.get_database_client(database_id)
        query = "SELECT * FROM c WHERE c.id != @excluded"
        options = {"parameters": [{"name": "@excluded", "value": "not_here"}], "max_item_count": 1}
        page_headers = []

        def target():
            item_client = client.client_connection.item_client
            with patch.object(item_client, "_send_raw", wraps=item_client._send_raw) as fetch:
                pager = database.query_containers(query, **options)
                pages = pager.by_page()
                first = list(next(pages))
                page_headers.append(dict(pager.get_response_headers()))
                token = pages.continuation_token
                remaining_pages = []
                for page in pages:
                    remaining_pages.append(list(page))
                    page_headers.append(dict(pager.get_response_headers()))
            assert fetch.call_count >= len(page_headers) == CONTAINER_COUNT
            assert_live_page_headers(page_headers)
            replay = [
                item
                for page in database.query_containers(query, **options).by_page(continuation_token=token)
                for item in page
            ]
            return first, token, remaining_pages, replay

        first, token, remaining_pages, replay = run_operation(client, target)
    finally:
        client.close()
    assert len(first) == 1 and token
    assert len(remaining_pages) == CONTAINER_COUNT - 1
    assert all(len(page) == 1 for page in remaining_pages)
    assert replay == [item for page in remaining_pages for item in page]
    assert not set(_ids(first)).intersection(_ids(replay))
    assert _ids(first + replay) == sorted(container_ids)
