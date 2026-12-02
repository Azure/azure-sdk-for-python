# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Tests that a request the SDK cannot run is refused with a clear error.

A failure while checking, building, sending, or reading a request reaches the caller
as the same error object. It is never retried on the old request path. A client that
was set up to use the old request path still runs it, but only by that choice.
"""

import asyncio
from common.async_test_helpers import run_async
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos._backend.capabilities import CAPABILITIES, OperationRouting
from azure.cosmos._backend.contracts import (
    BackendResponse,
    PreparedPageRequest,
    BackendPage,
    QueryScope,
)
from azure.cosmos._backend.cosmos_backend import CosmosBackend
from azure.cosmos.aio._backend.cosmos_backend import AsyncCosmosBackend
from azure.cosmos._backend.errors import (
    BindingProtocolError,
    PagePreflightError,
    UnsupportedQueryError,
)
from azure.cosmos._backend.operations import (
    OP_TO_BINDING_FUNCTION_NAME,
    STATELESS_PAGE_BINDING_FUNCTION_NAMES,
    RETAINED_PAGE_BINDING_FUNCTION_NAMES,
)


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def adapter(request):
    """Build a fake request adapter, in sync and async forms, that sends nothing over
    the network.

    Every test runs with both forms, because they are separate code and must behave
    the same.

    The adapter counts how many requests were sent and how many page sequences were
    closed. A test can make it fail before sending, while sending, or while reading
    the reply. `old_call` stands in for the old request path and must not be called
    unless a test chooses that path.
    """
    state = SimpleNamespace(error=None, preflight_error=None, closed=0, executed=0)

    def reply():
        state.executed += 1
        if state.error is not None:
            raise state.error
        return BackendResponse(200)

    def preflight(prepared):
        if state.preflight_error is not None:
            raise state.preflight_error

    class Sync(CosmosBackend):
        def execute(self, prepared, *, deadline=None):
            return reply()

        def execute_pages(self, prepared, *, deadline=None):
            try:
                reply()
                yield BackendPage(200)
            finally:
                state.closed += 1

    class Async(AsyncCosmosBackend):
        async def execute(self, prepared, *, deadline=None):
            return reply()

        async def execute_pages(self, prepared, *, deadline=None):
            try:
                reply()
                yield BackendPage(200)
            finally:
                state.closed += 1

    state.adapter = Async() if request.param else Sync()
    state.adapter.validate_page_request = MagicMock(side_effect=preflight)
    state.old_call = (AsyncMock if request.param else MagicMock)(return_value="old-path-result")
    state.build = MagicMock()
    state.process = MagicMock(return_value="result")

    def run(op="get_throughput", *, supported=True, paged=False, capability=None):
        state.build.return_value = (
            PreparedPageRequest(op=op, container_link="c")
            if paged
            else SimpleNamespace(op=op)
        )
        method = (
            state.adapter.run_page_operation if paged else state.adapter.run_operation
        )
        result = method(
            routing=OperationRouting(op, supported, capability=capability),
            build_request=state.build,
            process_response=state.process,
            legacy_call=state.old_call,
        )
        return run_async(result) if request.param else result

    state.run = run
    return state


def test_every_operation_has_a_support_policy_rust():
    """Every operation the SDK can send has an entry in the support policy table. So
    there is always a defined answer when a request for that operation cannot be
    run.
    """
    operations = (
        OP_TO_BINDING_FUNCTION_NAME.keys()
        | STATELESS_PAGE_BINDING_FUNCTION_NAMES.keys()
        | RETAINED_PAGE_BINDING_FUNCTION_NAMES.keys()
    )
    assert operations <= CAPABILITIES.keys()


@pytest.mark.parametrize("op", sorted(CAPABILITIES))
@pytest.mark.parametrize("paged", [False, True])
def test_unsupported_request_is_refused_before_anything_is_built_rust(adapter, op, paged):
    """For every operation, a request the SDK cannot run is refused before the request
    is built or sent, without using the old request path.
    """
    policy = CAPABILITIES[op]
    first_step = sorted(policy.operations)[0]
    # These resource operations reject unsupported inputs as argument errors.
    error_type = (
        TypeError
        if op in {
            "read_database",
            "get_database_throughput",
            "get_container_throughput",
            "read_feed_ranges",
            "feed_range_from_partition_key",
            "replace_database_throughput",
            "replace_throughput",
            "read_container",
            "delete_database",
            "create_container",
            "create_container_if_not_exists",
            "delete_container",
            "replace_container",
            "upsert_item",
            "replace_item",
            "delete_item",
            "execute_item_batch",
            "patch_item",
            "query_items",
        }
        else NotImplementedError
    )
    with pytest.raises(error_type) as caught:
        adapter.run(first_step, supported=False, capability=op, paged=paged)
    assert "Rust" not in str(caught.value) and "legacy Python" not in str(caught.value)
    adapter.old_call.assert_not_called()
    adapter.build.assert_not_called()
    assert adapter.executed == 0


@pytest.mark.parametrize("supported", [False, True])
def test_operation_without_a_policy_is_refused_rust(adapter, supported):
    """An operation with no entry in the policy table is refused, even when the request
    needs nothing unusual. This makes sure a new operation cannot be added without a
    policy.
    """
    with pytest.raises(NotImplementedError, match="does not support this operation: 'new_unregistered_op'"):
        adapter.run("new_unregistered_op", supported=supported)
    adapter.build.assert_not_called()
    adapter.old_call.assert_not_called()


def test_multi_step_policy_does_not_cover_unrelated_operations_rust(adapter):
    """Some calls, such as `create_database_if_not_exists`, run several steps under one
    policy. That policy covers only its own steps, so an unrelated operation that
    names it is refused.
    """
    with pytest.raises(NotImplementedError, match="does not support this operation: 'get_throughput'"):
        adapter.run("get_throughput", capability="create_database_if_not_exists")
    adapter.build.assert_not_called()


@pytest.mark.parametrize("paged", [False, True])
@pytest.mark.parametrize("phase", ["build", "execute", "process"])
@pytest.mark.parametrize(
    "error_type",
    [
        ValueError,
        PagePreflightError,
        UnsupportedQueryError,
        TimeoutError,
        asyncio.CancelledError,
    ],
)
def test_failures_are_not_retried_and_keep_the_original_error_rust(
    adapter, paged, phase, error_type
):
    """A failure while building the request, sending it, or reading the reply reaches
    the caller as the same error object, for single and paged calls.

    The error types include cancellation and the errors that mean the SDK cannot run
    the request. None of them are retried on the old request path, because the
    request may already have reached the service.

    A paged call closes its page sequence if it opened one. If building the request
    failed, no page sequence is opened.
    """
    error = error_type("original failure")
    if phase == "build":
        adapter.build.side_effect = error
    elif phase == "execute":
        adapter.error = error
    else:
        adapter.process.side_effect = error
    with pytest.raises(error_type) as failure:
        adapter.run("query_items" if paged else "get_throughput", paged=paged)
    assert failure.value is error
    adapter.old_call.assert_not_called()
    assert adapter.closed == int(paged and phase != "build")


@pytest.mark.parametrize(
    "op", sorted(STATELESS_PAGE_BINDING_FUNCTION_NAMES.keys() | RETAINED_PAGE_BINDING_FUNCTION_NAMES.keys())
)
def test_page_check_failure_is_raised_without_sending_rust(adapter, op):
    """If the page check fails for any paged operation, that same error reaches the
    caller. No request is sent and no response is processed.
    """
    error = PagePreflightError("missing export")
    adapter.preflight_error = error
    with pytest.raises(PagePreflightError) as failure:
        adapter.run(op, paged=True)
    assert failure.value is error
    adapter.old_call.assert_not_called()
    assert adapter.executed == 0
    adapter.process.assert_not_called()


def test_request_built_for_a_different_operation_is_refused_rust(adapter):
    """If the built request is for a different operation than the one requested, the
    SDK raises an internal error and sends nothing. Here a read was requested but
    the built request is a replace.
    """
    adapter.build.side_effect = lambda: SimpleNamespace(op="replace_throughput")
    with pytest.raises(BindingProtocolError, match="does not match"):
        adapter.run("get_throughput")
    assert adapter.executed == 0
    adapter.old_call.assert_not_called()


def test_page_check_failure_on_resumed_page_is_raised_without_sending_rust(adapter):
    """A page resumed from a continuation token also fails without sending anything
    when the page check fails.
    """
    adapter.preflight_error = PagePreflightError("missing export")
    adapter.build.side_effect = lambda: PreparedPageRequest(
        op="query_items", container_link="c", continuation="existing-token"
    )
    with pytest.raises(PagePreflightError):
        adapter.run("query_items", paged=True)
    adapter.old_call.assert_not_called()
    assert adapter.executed == 0


def test_unsupported_query_error_is_raised_unchanged_rust(adapter):
    """When the SDK cannot run a query, `UnsupportedQueryError` reaches the caller. The
    query is not sent through the old request path.
    """
    adapter.preflight_error = UnsupportedQueryError("unsupported plan")
    with pytest.raises(UnsupportedQueryError):
        adapter.run("query_items", paged=True)
    adapter.old_call.assert_not_called()


def test_throughput_replacement_policy_applies_to_both_steps_rust(monkeypatch):
    """Replacing throughput reads the current setting and then writes the new one. When
    the request cannot be run, both steps report the throughput replacement message,
    not the message for a single step.
    """
    from azure.cosmos._backend.capabilities import OpCapability, REPLACE_THROUGHPUT

    monkeypatch.setitem(
        CAPABILITIES, "get_throughput",
        OpCapability(frozenset({"get_throughput"}), unsupported_message="single-step policy"),
    )
    for op in ("get_throughput", "replace_throughput"):
        with pytest.raises(TypeError, match="throughput replacement"):
            OperationRouting(op, False, capability=REPLACE_THROUGHPUT).require_rust_support()
        OperationRouting(op, True, capability=REPLACE_THROUGHPUT).require_rust_support()


@pytest.mark.parametrize("paged", [False, True])
def test_old_request_path_still_runs_old_call_when_chosen_rust(adapter, paged):
    """When a client was set up to use the old request path, the old call runs and the
    new request is not built. This is a deliberate choice of path, not a fallback.
    """
    from azure.cosmos._backend.legacy import LEGACY_BACKEND
    from azure.cosmos.aio._backend.legacy import ASYNC_LEGACY_BACKEND

    adapter.adapter = (
        ASYNC_LEGACY_BACKEND if isinstance(adapter.adapter, AsyncCosmosBackend) else LEGACY_BACKEND
    )
    assert adapter.run(supported=False, paged=paged) == "old-path-result"
    adapter.old_call.assert_called_once()
    adapter.build.assert_not_called()
    adapter.process.assert_not_called()


def test_query_scope_is_checked_and_written_out_as_a_dictionary_rust():
    """A query covers the whole container by default, or one range given as a pair of
    boundary values. The scope is written out as a dictionary with the range as a
    list.

    A plain dictionary is refused as a scope. A range given as a list is also
    refused, because a list could be changed after it was checked. A wrong scope
    would search the wrong part of the container and return wrong results without an
    error.
    """
    assert QueryScope().as_dict() == {"feed_range": None, "allow_cross_partition": True}
    assert QueryScope(("00", "FF"), False).as_dict() == {
        "feed_range": ["00", "FF"],
        "allow_cross_partition": False,
    }
    with pytest.raises(TypeError, match="typed QueryScope"):
        PreparedPageRequest(op="query_items", container_link="c", query_scope={})
    with pytest.raises(ValueError):
        QueryScope(["00", "FF"])


def test_unused_batch_and_old_operation_types_are_absent_rust():
    """Batch requests run through the same path as other single operations. So there
    are no separate batch types, batch routing table, or batch method on the
    adapters. A removed operation type from earlier SDK versions must not come back
    either.

    A name that exists but does nothing could be imported and relied on by mistake.
    """
    from azure.cosmos._backend import contracts, operations

    for name in ("LegacyOperation", "PreparedBatch", "BatchResponse"):
        assert not hasattr(contracts, name)
    assert not hasattr(operations, "BATCH_TO_BINDING_METHOD")
    assert not hasattr(CosmosBackend, "execute_batch")
    assert not hasattr(AsyncCosmosBackend, "execute_batch")
