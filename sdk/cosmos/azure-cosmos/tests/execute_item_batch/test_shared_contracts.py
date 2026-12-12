# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Live execute_item_batch tests that run on both the sync and async clients."""

import uuid
from contextlib import AsyncExitStack
from unittest.mock import Mock

import pytest

from config import clients, resources
from config.settings import TestSettings
from execute_item_batch._helpers import invoke, requires_fault_probes, rule
from fault_injection._query_resume import set_rule

from azure.core import MatchConditions
from azure.cosmos import PartitionKey, _rust, exceptions, partition_key

pytestmark = pytest.mark.asyncio


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
async def test_batch_rejected_write_controls_leave_item_uncreated(fault_client):
    run = await fault_client()
    item = {"id": str(uuid.uuid4()), "pk": "batch-pk"}
    operations = [("create", (item,))]
    for options in ({"retry_write": 1}, {"availability_strategy": True}):
        with pytest.raises(TypeError, match=next(iter(options))):
            await invoke(run.container.execute_item_batch, operations, item["pk"], **options)
    run.batch_call.assert_not_called()
    results = await invoke(run.container.execute_item_batch, operations, item["pk"])
    assert results[0]["statusCode"] == 201
    run.batch_call.assert_called_once()


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("options,write_body", [({}, False), ({"no_response": True}, False), ({"no_response": False}, True)])
async def test_mixed_batch_result_bodies(fault_client, options, write_body):
    run = await fault_client()
    item = {"id": uuid.uuid4().hex, "pk": "mixed"}
    ops = [("create", (item,)), ("read", (item["id"],)), ("delete", (item["id"],))]
    result = await invoke(run.container.execute_item_batch, ops, item["pk"], **options)
    assert [row["statusCode"] for row in result] == [201, 200, 204]
    assert result[0]["resourceBody"]["id"] == item["id"] if write_body else not result[0].get("resourceBody")
    if write_body or result[1].get("resourceBody") is not None:
        assert result[1]["resourceBody"]["id"] == item["id"]
    assert not result[2].get("resourceBody")


@pytest.mark.cosmosEmulator
async def test_batch_none_options(fault_client):
    # Triggers are not supported for batches, so pre_trigger_include and
    # post_trigger_include are not passed here.
    run = await fault_client()
    pk_value = "batch-pk"
    id1, id2 = str(uuid.uuid4()), str(uuid.uuid4())
    ops = [
        ("create", ({"id": id1, "pk": pk_value},)),
        ("create", ({"id": id2, "pk": pk_value},)),
    ]
    batch_result = await invoke(
        run.container.execute_item_batch,
        ops,
        partition_key=pk_value,
        session_token=None,
        priority=None,
        throughput_bucket=None,
    )
    run.batch_call.assert_called_once()
    assert [row["statusCode"] for row in batch_result] == [201, 201]
    assert all(not row.get("resourceBody") for row in batch_result)


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosEmulator
async def test_batch_headers_lsn_and_session_progression(fault_client):
    run = await fault_client()
    container = run.container
    # The container is shared, so use a new partition for the fixed ids.
    pk = "p-" + str(uuid.uuid4())
    upsert_response = await invoke(container.upsert_item, {"id": "seed", "pk": pk})
    lsn = upsert_response.get_response_headers()["lsn"]
    response_session_token = upsert_response.get_response_headers()[
        "x-ms-session-token"
    ]
    await invoke(
        container.replace_item, "seed", {"id": "seed", "pk": pk, "replace": True}
    )
    batch = [("create", ({"id": "item" + str(i), "pk": pk},)) for i in range(50)]
    batch_response = await invoke(
        container.execute_item_batch, batch, partition_key=pk
    )
    run.batch_call.assert_called_once()
    assert len(batch_response.get_response_headers()) > 0
    assert int(lsn) + 1 < int(batch_response.get_response_headers()["lsn"])
    batch_response_token = batch_response.get_response_headers()["x-ms-session-token"]
    assert response_session_token
    assert batch_response_token
    assert batch_response_token != response_session_token


@pytest.mark.cosmosEmulator
async def test_batch_top_level_conditions_are_rejected(fault_client):
    # The service ignores a condition on the batch call itself, so the SDK rejects it before sending.
    # Conditions on individual operations inside the batch are still supported.
    run = await fault_client()
    batch_operations = [("create", ({"id": str(uuid.uuid4()), "pk": 0},))]
    with pytest.raises(TypeError, match=r"execute_item_batch\(\) does not support batch-wide etag"):
        await invoke(
            run.container.execute_item_batch,
            batch_operations,
            partition_key=0,
            etag=str(uuid.uuid4()),
            match_condition=MatchConditions.IfModified,
        )
    run.batch_call.assert_not_called()


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosEmulator
async def test_batch_request_throughput_bucket(
    asynchronous, observer, monkeypatch
):
    # The shared container uses /pk as its partition key.
    # The container is shared, so use a new partition for the fixed ids.
    pk = "Microsoft-" + str(uuid.uuid4())
    batch = [("create", ({"id": "item" + str(i), "pk": pk},)) for i in range(100)]
    async with AsyncExitStack() as stack:
        factory = clients.create_data_client_async if asynchronous else clients.create_data_client
        # Keep normal throttle retries; the fault fixture disables them deliberately.
        client = factory(throughput_bucket=2)
        if asynchronous:
            await stack.enter_async_context(client)
        else:
            stack.enter_context(client)
        container = client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(observer.id)
        name = "execute_item_batch_async" if asynchronous else "execute_item_batch"
        batch_call = Mock(wraps=getattr(_rust, name))
        monkeypatch.setattr(_rust, name, batch_call)
        result = await invoke(
            container.execute_item_batch,
            batch,
            partition_key=pk,
            throughput_bucket=3,
            no_response=False,
        )
    batch_call.assert_called_once()
    prepared = batch_call.call_args.args[1]
    assert prepared.settings.throughput_bucket == 3
    assert prepared.op == "execute_item_batch"
    assert len(result) == 100
    assert all(item["statusCode"] == 201 for item in result)
    assert {item["resourceBody"]["id"] for item in result} == {
        "item" + str(i) for i in range(100)
    }


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosLong
@pytest.mark.cosmosEmulator
async def test_batch_unicode_write_read_delete(fault_client):
    run = await fault_client(enable_compact_utf8_item_writes=True)
    key = "\u65e5\u672c"
    content = "batch \u0e44\u0e17\u0e22 \u65e5\u672c \U0001f389"
    identifier = "utf8-batch-" + key + "-" + str(uuid.uuid4())
    batch_result = await invoke(
        run.container.execute_item_batch,
        [("create", ({"id": identifier, "pk": key, "content": content},))],
        partition_key=key,
    )
    assert batch_result[0]["statusCode"] == 201
    body = run.batch_call.call_args.args[1].body_bytes
    assert isinstance(body, bytes)
    assert content in body.decode("utf-8")
    assert "\\u65e5" not in body.decode("utf-8")
    read_batch_result = await invoke(
        run.container.execute_item_batch, [("read", (identifier,))], partition_key=key, no_response=False
    )
    assert read_batch_result[0]["statusCode"] == 200
    assert read_batch_result[0]["resourceBody"]["content"] == content
    body = run.batch_call.call_args.args[1].body_bytes
    assert key not in body.decode("utf-8")
    assert "\\u65e5" in body.decode("utf-8")
    delete_batch_result = await invoke(
        run.container.execute_item_batch, [("delete", (identifier,))], partition_key=key
    )
    assert delete_batch_result[0]["statusCode"] == 204
    body = run.batch_call.call_args.args[1].body_bytes
    assert key not in body.decode("utf-8")
    assert "\\u65e5" in body.decode("utf-8")
    assert run.batch_call.call_count == 3


@pytest.mark.cosmosAADLong
@pytest.mark.cosmosLong
async def test_batch_same_name_container_recreation(fault_client, batch_database):
    run = await fault_client()
    identifier = "batch_recreate_" + uuid.uuid4().hex
    container = run.client.get_database_client(batch_database.id).get_container_client(
        identifier
    )
    owned = False
    try:
        for field in ("PK", "partkey"):
            if owned:
                resources.retry_control_plane(
                    batch_database.delete_container, identifier
                )
                owned = False
            resources.create_owned_container(
                batch_database,
                id=identifier,
                partition_key=PartitionKey(path="/" + field),
            )
            owned = True
            batch_operations = [
                ("create", ({"id": "item" + str(i), field: "Microsoft"},))
                for i in range(100)
            ]
            batch_response = await invoke(
                container.execute_item_batch,
                batch_operations=batch_operations,
                partition_key="Microsoft",
            )
            assert len(batch_response) == 100
            assert all(item["statusCode"] == 201 for item in batch_response)
        assert run.batch_call.call_count == 2
    finally:
        if owned:
            resources.retry_control_plane(batch_database.delete_container, identifier)


@pytest.mark.cosmosAADLong
@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("variant", ["none", "null-sentinel", "undefined"])
@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("asynchronous", [
    pytest.param(False, marks=pytest.mark.unittest, id="sync"), pytest.param(True, id="async"),
])
async def test_batch_null_and_undefined_partition_keys(
    fault_client, batch_database, version, variant, asynchronous
):
    run = await fault_client()
    identifier = "batch_keys_" + uuid.uuid4().hex
    resources.create_owned_container(
        batch_database,
        id=identifier,
        partition_key=PartitionKey(path="/pk", kind="Hash", version=version),
    )
    try:
        container = run.client.get_database_client(
            batch_database.id
        ).get_container_client(identifier)
        document = {"id": str(uuid.uuid4())}
        if variant == "undefined":
            key = partition_key.NonePartitionKeyValue
        else:
            document["pk"] = None
            key = None if variant == "none" else partition_key.NullPartitionKeyValue
        response = await invoke(
            container.execute_item_batch, [("upsert", (document,))], partition_key=key, no_response=False
        )
        run.batch_call.assert_called_once()
        assert len(response) == 1
        item = response[0]["resourceBody"]
        if variant == "undefined":
            assert None not in item
            assert "pk" not in item
        else:
            assert item["pk"] is None
        stored = await invoke(container.read_item, document["id"], partition_key=key)
        assert stored["id"] == document["id"]
        assert ("pk" in stored, stored.get("pk")) == (
            "pk" in document,
            document.get("pk"),
        )
    finally:
        resources.retry_control_plane(batch_database.delete_container, identifier)


@pytest.mark.cosmosAADLong
@pytest.mark.parametrize("arity,supplied", [(2, 1), (2, 3), (3, 1), (3, 2)])
@pytest.mark.cosmosEmulator
@pytest.mark.cosmosSdkFaultInjection
@requires_fault_probes
async def test_batch_hierarchical_key_arity_rejection_and_recovery(
    fault_client, batch_database, arity, supplied
):
    identifier = "batch_hpk_" + uuid.uuid4().hex
    observer = resources.create_owned_container(
        batch_database,
        id=identifier,
        partition_key=PartitionKey(
            path=["/state", "/city", "/zipcode"][:arity], kind="MultiHash"
        ),
    )
    try:
        fault = rule(observer, error_type="ConnectionError")
        run = await fault_client([fault])
        container = run.client.get_database_client(
            batch_database.id
        ).get_container_client(identifier)
        body = {
            "id": str(uuid.uuid4()),
            "state": "WA",
            "city": "Redmond",
            "zipcode": "98052",
        }
        values = ["WA", "Redmond", "98052"]
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            await invoke(
                container.execute_item_batch,
                [("create", (body,))],
                partition_key=values[:supplied],
            )
        if supplied < arity:
            assert (caught.value.status_code, caught.value.sub_status) == (400, 1001)
            assert (
                "Partition key provided either doesn't correspond to definition in the collection "
                "or doesn't match partition key field values specified in the document."
            ) in caught.value.message
        else:
            assert (caught.value.status_code, caught.value.sub_status) == (400, 20101)
            assert "Partition key supplies more components" in caught.value.message
        run.batch_call.assert_called_once()
        assert _rust._debug_fault_injection_rule_hit_count(run.handle, fault["id"]) == 0
        with pytest.raises(exceptions.CosmosResourceNotFoundError) as missing:
            await invoke(observer.read_item, body["id"], partition_key=values[:arity])
        assert missing.value.status_code == 404

        set_rule(run.handle, fault["id"], False)
        run.batch_call.reset_mock()
        response = await invoke(
            container.execute_item_batch,
            [("create", (body,))],
            partition_key=values[:arity],
        )
        run.batch_call.assert_called_once()
        assert [result["statusCode"] for result in response] == [201]
        stored = await invoke(
            observer.read_item, body["id"], partition_key=values[:arity]
        )
        assert all(stored[field] == value for field, value in body.items())
    finally:
        resources.retry_control_plane(batch_database.delete_container, identifier)


@pytest.mark.cosmosAADLong
@pytest.mark.parametrize("arities", [(2, 3), (3, 2)])
@pytest.mark.cosmosEmulator
async def test_batch_recreated_hierarchical_key_definition(
    fault_client, batch_database, arities
):
    run = await fault_client()
    identifier = "batch_hpk_recreate_" + uuid.uuid4().hex
    container = run.client.get_database_client(batch_database.id).get_container_client(
        identifier
    )
    owned = False
    try:
        for arity in arities:
            if owned:
                resources.retry_control_plane(
                    batch_database.delete_container, identifier
                )
                owned = False
            resources.create_owned_container(
                batch_database,
                id=identifier,
                partition_key=PartitionKey(
                    path=["/state", "/city", "/zipcode"][:arity], kind="MultiHash"
                ),
            )
            owned = True
            body = {
                "id": str(uuid.uuid4()),
                "state": "WA",
                "city": "Redmond",
                "zipcode": "98052",
            }
            key = ["WA", "Redmond", "98052"][:arity]
            response = await invoke(
                container.execute_item_batch, [("create", (body,))], partition_key=key
            )
            assert [result["statusCode"] for result in response] == [201]
            # Clients with the same endpoint, key, and settings share one driver and its
            # session tokens. A unique suffix gives the observer its own driver, so it never
            # sends the deleted container's session token (404/1002, surfaced as 503/20310).
            # The batch's own session token keeps the read from missing the new write.
            batch_session_token = response.get_response_headers()["x-ms-session-token"]
            with clients.create_setup_client(
                user_agent_suffix="observer-" + uuid.uuid4().hex[:12]
            ) as observer_client:
                observer = observer_client.get_database_client(
                    batch_database.id
                ).get_container_client(identifier)
                stored = await invoke(
                    observer.read_item, body["id"], partition_key=key,
                    session_token=batch_session_token,
                )
            assert all(stored[field] == value for field, value in body.items())
        assert run.batch_call.call_count == 2
    finally:
        if owned:
            resources.retry_control_plane(batch_database.delete_container, identifier)
