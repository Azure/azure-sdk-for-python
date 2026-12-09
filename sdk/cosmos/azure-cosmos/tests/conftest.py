# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
# cspell:ignore markexpr

import os
import subprocess

import pytest

from azure.cosmos._backend.constants import FAULT_INJECTION_ENV_VAR
from config import clients, resources
from config.settings import TestSettings

# Probe-enabled tests may pass _fault_injection_rules with this additional opt-in.
os.environ[FAULT_INJECTION_ENV_VAR] = "1"

cosmos_sync_client = None
_live_resources_initialized = False


def pytest_sessionstart(session):
    if os.environ.get("COSMOS_REQUIRE_TEST_PROBES") == "1":
        from azure.cosmos import _rust

        if not hasattr(_rust, "_AsyncOperationProbe") or not callable(getattr(_rust, "_debug_operation_count", None)):
            raise pytest.UsageError("This test lane requires a wheel built with --features test-probes.")


@pytest.fixture
def credential_owner_loop():
    """Provide a caller-owned running loop for blocking bridge unit tests."""
    import asyncio
    import threading

    loop = asyncio.new_event_loop()
    started = threading.Event()

    def run():
        asyncio.set_event_loop(loop)
        loop.call_soon(started.set)
        try:
            loop.run_forever()
        finally:
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(loop.shutdown_asyncgens())
            asyncio.set_event_loop(None)
            loop.close()

    thread = threading.Thread(target=run, name="test-credential-owner", daemon=True)
    thread.start()
    try:
        assert started.wait(5), "credential owner loop did not start"
        yield loop
    finally:
        if loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
        thread.join(5)
        assert not thread.is_alive(), "credential owner loop did not stop"


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):  # pylint: disable=unused-argument
    """Add a timed-out child process's output to the failure report.

    When ``subprocess.run`` stops a child process for running too long, the output
    the child wrote so far is kept on the exception, but pytest does not show it.
    That output can include the stacks printed by ``sdk_subprocess`` diagnostics.
    """
    outcome = yield
    if call.excinfo is None:
        return
    error = call.excinfo.value
    seen = set()
    while error is not None and not isinstance(error, subprocess.TimeoutExpired) and id(error) not in seen:
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    if not isinstance(error, subprocess.TimeoutExpired):
        return
    report = outcome.get_result()
    for name, data in (("stdout", error.stdout), ("stderr", error.stderr)):
        if not data:
            continue
        text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        title = f"Child process {name} before the timeout"
        if hasattr(report.longrepr, "addsection"):
            report.longrepr.addsection(title, text)
        else:
            report.sections.append((title, text))


def _get_setup_client():
    """Build the shared setup client the first time something actually needs it.

    Creating a client used to happen when this file was imported, which meant
    every test run tried to reach a Cosmos account -- including runs of the
    unit tests, which do not talk to a service at all and would just hang when
    no account was reachable. Building it on demand keeps those runs offline.
    """
    global cosmos_sync_client  # pylint: disable=global-statement
    if cosmos_sync_client is None:
        cosmos_sync_client = clients.create_setup_client()
    return cosmos_sync_client


def pytest_collection_finish(session):
    """Create the shared databases and containers only if the run needs them.

    Runs after pytest has worked out which tests it is about to run. If every
    one of them is a unit test (files named ``*_unit.py``) or is marked
    ``cosmosCustomerWheel`` or ``cosmosGatewayV2``, there are no shared resources to set up,
    so this returns immediately. That is what
    lets the routing tests for ``list_databases`` and the other operations run
    with no Cosmos account and no emulator.
    Do not provision for collection-only or aborted runs. An explicit request
    to continue after collection errors still needs setup for runnable tests.
    """
    if (
        session.config.option.collectonly
        or (session.testsfailed and not session.config.option.continue_on_collection_errors)
        or not session.items
        or all(
            item.path.name.endswith("_unit.py")
            or item.get_closest_marker("cosmosCustomerWheel") is not None
            or item.get_closest_marker("cosmosGatewayV2") is not None
            for item in session.items
        )
    ):
        return

    global _live_resources_initialized  # pylint: disable=global-statement
    client = _get_setup_client()
    resources.create_database_if_not_exist(client)
    # Track ownership before container setup, so partial setup is also cleaned up.
    _live_resources_initialized = True
    resources.create_single_partition_container_if_not_exist(client)
    resources.create_multi_partition_container_if_not_exist(client)
    resources.create_single_partition_prefix_pk_container_if_not_exist(client)
    resources.create_multi_partition_prefix_pk_container_if_not_exist(client)
    resources.wait_for_shared_containers_in_regions()
    if TestSettings.data_auth_mode == "aad" and not TestSettings.is_emulator:
        marker = session.config.option.markexpr
        if marker in ("cosmosAADCircuitBreaker", "cosmosAADCircuitBreakerMultiRegion"):
            resources.wait_for_aad_reads(point_read_only=marker == "cosmosAADCircuitBreakerMultiRegion")


def pytest_sessionfinish(session, exitstatus):
    """
    Called after whole test run finished, right before
    returning the exit status to the system.
    """
    global _live_resources_initialized  # pylint: disable=global-statement
    try:
        if _live_resources_initialized:
            resources.try_delete_database(cosmos_sync_client)
    finally:
        _live_resources_initialized = False
        _close_setup_client()


def _close_setup_client():
    global cosmos_sync_client  # pylint: disable=global-statement
    client, cosmos_sync_client = cosmos_sync_client, None
    if client is not None:
        client.close()


def pytest_unconfigure(config):
    """Close a client even when pytest exits before session cleanup."""
    _close_setup_client()
