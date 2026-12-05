# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Database-read budgets and failures at the Python-to-binding boundary."""

import asyncio
import inspect
import json
from unittest.mock import MagicMock

import pytest

from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from common.test_client_timeout_defaults_unit import client_setup as case, clock as clock


def _complete(value):
    return asyncio.run(value) if inspect.isawaitable(value) else value


def _response(body, status=200):
    return status, 0, {"x-ms-request-charge": "1", "x-ms-substatus": "0"}, json.dumps(body).encode(), None


def _offer():
    return {"Offers": [{"content": {"offerThroughput": 4000}, "_self": "offers/offer/"}]}


def test_async_hook_rejected_before_database_or_offer_read_rust(case):
    async def hook(headers, offers):
        pass

    database = case.client.get_database_client("sales")
    metadata = case.add_fake_request("read_database")
    lookup = case.add_fake_request("get_throughput")
    with pytest.raises(TypeError, match=r"DatabaseProxy\.get_throughput response_hook must be synchronous"):
        _complete(database.get_throughput(response_hook=hook))
    metadata.assert_not_called()
    lookup.assert_not_called()


@pytest.mark.parametrize("resource", ["database", "container"])
@pytest.mark.parametrize("method,args", [("get_throughput", ()), ("replace_throughput", (400,))])
@pytest.mark.parametrize("options", [
    {"session_token": "0:-1#1"}, {"session_token": None},
    {"request_options": {"sessionToken": "0:-1#1"}},
    {"request_options": {}, "feed_options": {"session_token": None}},
])
def test_session_token_rejected_before_throughput_requests_rust(case, resource, method, args, options):
    database = case.client.get_database_client("sales")
    owner = database if resource == "database" else database.get_container_client("orders")
    with pytest.raises(TypeError, match="session_token"):
        _complete(getattr(owner, method)(*args, **options))
    case.open_handle.assert_not_called()


@pytest.mark.parametrize("resource", ["database", "container"])
@pytest.mark.parametrize("name,options", [
    ("max_item_count", {"max_item_count": 2}), ("max_item_count", {"max_item_count": False}),
    ("max_item_count", {"max_item_count": None}), ("max_item_count", {"request_options": {"maxItemCount": None}}),
    ("max_item_count", {"request_options": {}, "feed_options": {"max_item_count": 2}}),
    ("priority", {"priority": "Low"}), ("priority", {"priority": None}),
    ("priority", {"request_options": {}, "feed_options": {"priorityLevel": "High"}}),
    ("throughput_bucket", {"throughput_bucket": 3}), ("throughput_bucket", {"throughput_bucket": None}),
    ("throughput_bucket", {"request_options": {"throughputBucket": 0}}),
    ("read_consistency_strategy", {"read_consistency_strategy": "Eventual"}),
    ("read_consistency_strategy", {"read_consistency_strategy": None}),
    ("read_consistency_strategy", {"request_options": {"read_consistency_strategy": "Session"}}),
    ("read_consistency_strategy", {"request_options": {}, "feed_options": {"read_consistency_strategy": None}}),
])
def test_unsupported_read_options_rejected_before_metadata_or_offer_lookup_rust(case, resource, name, options):
    database = case.client.get_database_client("sales")
    owner = database if resource == "database" else database.get_container_client("orders")
    metadata = case.add_fake_request("read_" + resource)
    lookup = case.add_fake_request("get_throughput")
    with pytest.raises(TypeError, match=f"get_throughput.*{name}"):
        _complete(owner.get_throughput(**options))
    metadata.assert_not_called()
    lookup.assert_not_called()


@pytest.mark.parametrize("resource", ["database", "container"])
def test_get_throughput_signature_has_no_read_strategy_rust(case, resource):
    database = case.client.get_database_client("sales")
    owner = database if resource == "database" else database.get_container_client("orders")
    assert "read_consistency_strategy" not in inspect.signature(owner.get_throughput).parameters


@pytest.mark.parametrize(
    "options,budget",
    [
        ({}, 1),
        ({"timeout": None}, 1),
        ({"timeout": 2}, 2),
        ({"request_options": {"timeout": 2}}, 2),
        ({"timeout": 3, "request_options": {"timeout": 2}}, 3),
    ],
)
@pytest.mark.parametrize("warm", [False, True])
def test_read_shares_budget_and_next_call_resets_rust(case, clock, options, budget, warm):
    calls = []

    def metadata(*args, **kwargs):
        calls.append(("metadata", kwargs["timeout_seconds"]))
        clock[0] += 0.75
        return _response({"id": "sales", "_self": "dbs/rid/", "_rid": "rid"})

    def offers(*args, **kwargs):
        calls.append(("offers", kwargs["timeout_seconds"]))
        return _response(_offer())

    case.add_fake_request("read_database", side_effect=metadata)
    case.add_fake_request("get_throughput", side_effect=offers)
    database = case.client.get_database_client("sales")
    if warm:
        _complete(database.read())
        calls.clear()
    original = json.loads(json.dumps(options))
    assert _complete(database.get_throughput(**options)).offer_throughput == 4000
    assert calls == ([("metadata", budget)] if not warm else []) + [
        ("offers", budget - (0.75 if not warm else 0)),
    ]
    assert options == original
    calls.clear()
    _complete(database.get_throughput())
    assert calls == [("offers", 1)]


@pytest.mark.parametrize("phase", ["metadata", "offers"])
def test_expired_read_skips_callback_and_does_not_replay_rust(case, clock, phase):
    hook = MagicMock()

    def metadata(*args, **kwargs):
        clock[0] += 1.25 if phase == "metadata" else 0.25
        return _response({"id": "sales", "_self": "dbs/rid/", "_rid": "rid"})

    def offers(*args, **kwargs):
        assert kwargs["timeout_seconds"] == 0.75
        clock[0] += 1
        return _response(_offer())

    case.add_fake_request("read_database", side_effect=metadata)
    dispatch = case.add_fake_request("get_throughput", side_effect=offers)
    with pytest.raises(CosmosClientTimeoutError):
        _complete(case.client.get_database_client("sales").get_throughput(response_hook=hook))
    assert dispatch.call_count == (phase == "offers")
    hook.assert_not_called()


@pytest.mark.parametrize("phase", ["metadata", "offers"])
def test_read_service_failure_keeps_error_and_skips_callback_rust(case, phase):
    hook = MagicMock()
    case.add_fake_request(
        "read_database",
        result=_response({"id": "sales", "_self": "dbs/rid/"}, 403 if phase == "metadata" else 200),
    )
    dispatch = case.add_fake_request("get_throughput", result=_response({"message": "denied"}, 403))
    with pytest.raises(CosmosHttpResponseError) as caught:
        _complete(case.client.get_database_client("sales").get_throughput(response_hook=hook))
    assert caught.value.status_code == 403
    assert caught.value.headers["x-ms-request-charge"] == "1"
    assert dispatch.call_count == (phase == "offers")
    hook.assert_not_called()


def test_read_callback_timeout_is_not_reclassified_rust(case):
    failure = TimeoutError("customer callback")
    hook = MagicMock(side_effect=failure)
    case.add_fake_request("get_throughput", result=_response(_offer()))
    database = case.client.get_database_client("sales")
    database._properties = {"_self": "dbs/rid/"}
    with pytest.raises(TimeoutError) as caught:
        _complete(database.get_throughput(response_hook=hook))
    assert caught.value is failure
    hook.assert_called_once()


@pytest.mark.parametrize("phase", ["metadata", "offers"])
@pytest.mark.parametrize("case", [True], indirect=True, ids=["async"])
def test_async_cancellation_stops_current_phase_and_skips_callback_rust(case, phase):
    async def run():
        entered = asyncio.Event()
        cancelled = asyncio.Event()
        hook = MagicMock()

        async def pending(*args, **kwargs):
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        case.add_fake_request(
            "read_database",
            side_effect=pending if phase == "metadata" else None,
            result=_response({"id": "sales", "_self": "dbs/rid/"}),
        )
        dispatch = case.add_fake_request(
            "get_throughput",
            side_effect=pending if phase == "offers" else None,
            result=_response(_offer()),
        )
        task = asyncio.create_task(case.client.get_database_client("sales").get_throughput(response_hook=hook))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert cancelled.is_set()
        assert dispatch.call_count == (phase == "offers")
        hook.assert_not_called()

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["metadata", "offers"])
@pytest.mark.parametrize("case", [True], indirect=True, ids=["async"])
def test_async_deadline_cancels_pending_phase_and_awaits_cleanup_rust(case, phase):
    async def run():
        cancelled = asyncio.Event()
        hook = MagicMock()

        async def pending(*args, **kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        case.add_fake_request(
            "read_database",
            side_effect=pending if phase == "metadata" else None,
            result=_response({"id": "sales", "_self": "dbs/rid/"}),
        )
        dispatch = case.add_fake_request(
            "get_throughput",
            side_effect=pending if phase == "offers" else None,
            result=_response(_offer()),
        )
        with pytest.raises(CosmosClientTimeoutError):
            await asyncio.wait_for(
                case.client.get_database_client("sales").get_throughput(response_hook=hook),
                timeout=3,
            )
        assert cancelled.is_set()
        assert dispatch.call_count == (phase == "offers")
        hook.assert_not_called()

    asyncio.run(run())
