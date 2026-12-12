# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Live conditional (etag + match_condition) ``delete_item`` behavior."""

import os
import uuid
import warnings

import pytest

from azure.core import MatchConditions
from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.exceptions import CosmosAccessConditionFailedError, CosmosResourceNotFoundError
from common._operation_checks import run_operation

pytestmark = pytest.mark.cosmosEmulator


@pytest.fixture
def container():
    """Yield a ``/pk`` container in an owned database that is deleted afterwards."""
    with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        database = client.create_database("delete_conditions_" + uuid.uuid4().hex)
        try:
            yield client, database.create_container("orders", partition_key=PartitionKey(path="/pk"))
        finally:
            client.delete_database(database.id)


def test_delete_with_stale_etag_if_not_modified_raises_precondition_failed(container):
    """Deleting with an outdated etag and IfNotModified fails with 412 and keeps the item.

    The item is changed after its etag is captured, so the service rejects the optimistic-concurrency
    delete and the SDK raises the typed precondition error.
    """
    client, orders = container
    item_id = uuid.uuid4().hex
    stale_etag = orders.create_item({"id": item_id, "pk": "a"}).get_response_headers()["etag"]
    orders.upsert_item({"id": item_id, "pk": "a", "bumped": True})

    with pytest.raises(CosmosAccessConditionFailedError) as caught:
        run_operation(client, lambda: orders.delete_item(
            item_id, partition_key="a", etag=stale_etag, match_condition=MatchConditions.IfNotModified,
        ))
    assert caught.value.status_code == 412
    assert orders.read_item(item_id, partition_key="a")["bumped"] is True


def test_delete_keeps_feed_options_condition_when_request_options_are_also_given(container):
    """A condition in feed_options still applies when request_options is also given.

    The item changes after its etag is read, so both deletes fail with 412 and the item stays.
    The SDK does not change either dictionary the app passed in.
    """
    _, orders = container
    order = orders.create_item({"id": "order-42", "pk": "a"}, no_response=False)
    orders.upsert_item({"id": order["id"], "pk": "a", "version": 2})
    feed_options = {"accessCondition": {"type": "IfMatch", "condition": order["_etag"]}}
    with pytest.raises(CosmosAccessConditionFailedError):
        orders.delete_item(order["id"], partition_key="a", feed_options=feed_options)
    assert orders.read_item(order["id"], partition_key="a")["version"] == 2

    request_options = {}
    with pytest.raises(CosmosAccessConditionFailedError):
        orders.delete_item(order["id"], partition_key="a", request_options=request_options, feed_options=feed_options)
    assert orders.read_item(order["id"], partition_key="a")["version"] == 2
    assert request_options == {}
    assert feed_options == {"accessCondition": {"type": "IfMatch", "condition": order["_etag"]}}


def test_delete_with_current_etag_if_not_modified_succeeds_without_warning(container):
    """Deleting with the current etag and IfNotModified removes the item and emits no DeprecationWarning.

    On delete, etag and match_condition are the meaningful concurrency primitive, not deprecated inputs.
    """
    client, orders = container
    item_id = uuid.uuid4().hex
    current_etag = orders.create_item({"id": item_id, "pk": "a"}).get_response_headers()["etag"]

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        result = run_operation(client, lambda: orders.delete_item(
            item_id, partition_key="a", etag=current_etag, match_condition=MatchConditions.IfNotModified,
        ))

    assert result == {}
    assert "x-ms-request-charge" in result.get_response_headers()
    offending = [
        str(w.message) for w in recorded
        if issubclass(w.category, DeprecationWarning)
        and ("etag" in str(w.message) or "match_condition" in str(w.message))
    ]
    assert not offending, offending
    with pytest.raises(CosmosResourceNotFoundError):
        orders.read_item(item_id, partition_key="a")
