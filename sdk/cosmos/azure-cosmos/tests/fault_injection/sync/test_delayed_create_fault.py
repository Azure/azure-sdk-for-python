# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A create that a fault rule delays and fails with 502, and a control without the fault.

The control uses a new client and also checks the returned and stored fields.
An immediate 502 rule is checked here as well.
"""
import os
import time
import uuid

import pytest

from azure.cosmos import CosmosClient, exceptions
from config.clients import create_test_client
from config.diagnostics import _extension_operation_count, fault_rule_hit_count
from fault_injection._delayed_create import OPERATION_TIMEOUT, assert_control, assert_failure, assert_route, create_rule, emit

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.cosmosSdkFaultInjection]


@pytest.mark.timeout(180)
@pytest.mark.parametrize("inject", [True, False], ids=["delayed-502", "no-injection"])
def test_throws_injected_error(owned_target, inject):
    database_id, owned_container = owned_target
    item_id = uuid.uuid4().hex
    item = {"id": item_id, "pk": item_id, "name": "sample document", "key": "value"}
    rule_id = "create-502-" + uuid.uuid4().hex
    with create_test_client(
        CosmosClient,
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"],
        read_consistency_strategy="Session",
        fault_rules=[create_rule(rule_id, owned_container.id, inject)],
    ) as client:
        container = client.get_database_client(database_id).get_container_client(owned_container.id)
        container.read()
        assert fault_rule_hit_count(client, rule_id) == 0
        before = _extension_operation_count()
        start = time.perf_counter()
        error = None
        returned = None
        try:
            returned = container.create_item(body=item, timeout=OPERATION_TIMEOUT, no_response=False)
        except exceptions.CosmosHttpResponseError as caught:
            error = caught
        elapsed = time.perf_counter() - start
        after = _extension_operation_count()
        hits = fault_rule_hit_count(client, rule_id)
        emit("operation", surface="sync", inject=inject, rule_id=rule_id,
             database_id=database_id, item=item,
             elapsed=elapsed, hits=hits, status=None if error is None else error.status_code,
             operation_delta=after - before)
        assert_route(before, after)
        if inject:
            assert_failure(error, elapsed, hits)
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as absent:
                owned_container.read_item(item_id, partition_key=item_id)
            assert absent.value.status_code == 404
            emit("stored_state", surface="sync", inject=True, item_id=item_id, status=404)
        else:
            assert error is None, "The no-injection create failed"
            stored = owned_container.read_item(item_id, partition_key=item_id)
            assert_control(returned, stored, item, hits)
            with pytest.raises(AssertionError, match="Expected a Cosmos HTTP failure"):
                assert_failure(error, elapsed, hits)
            emit("stored_state", surface="sync", inject=False,
                 item_id=item_id, fields={field: stored[field] for field in item})


@pytest.mark.timeout(180)
def test_create_item_502_fault_rule(owned_target):
    """A create matched by a plain 502 fault rule fails with that status."""
    database_id, owned_container = owned_target
    rule_id = "create-item-502-" + uuid.uuid4().hex
    with create_test_client(
        CosmosClient,
        os.environ["ACCOUNT_HOST"],
        os.environ["ACCOUNT_KEY"],
        read_consistency_strategy="Session",
        fault_rules=[
            {
                "id": rule_id,
                "operation_type": "CreateItem",
                "container_id": owned_container.id,
                "status_code": 502,
            }
        ],
    ) as client:
        container = client.get_database_client(database_id).get_container_client(owned_container.id)
        item_id = str(uuid.uuid4())
        with pytest.raises(exceptions.CosmosHttpResponseError) as error:
            container.create_item(
                {
                    "id": item_id,
                    "pk": item_id,
                    "name": "sample document",
                    "key": "value",
                }
            )

        assert error.value.status_code == 502
        assert fault_rule_hit_count(client, rule_id) > 0
