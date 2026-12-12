# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
# cspell:ignore markexpr

import os
import subprocess

import pytest

import test_config
from config import resources
from azure.cosmos import CosmosClient as CosmosSyncClient

# Tests may pass _fault_injection_rules only when this is set and the package was built with test probes.
os.environ["COSMOS_ENABLE_FAULT_INJECTION"] = "1"

_PROBE_FUNCTIONS = (
    "_debug_operation_count",
    "_debug_attempt_count",
    "_debug_retry_count",
    "_debug_fault_injection_rule_hit_count",
    "_debug_set_fault_injection_rule_enabled",
    "_debug_cached_account_regions",
    "_create_in_memory_emulator_runtime",
    "_AsyncOperationProbe",
)

cosmos_sync_client = None


def pytest_addoption(parser):
    # Registered here too (not just tests/fault_injection/conftest.py) because pytest only calls
    # pytest_addoption on "initial" conftests collected before CLI parsing. CI invokes pytest over
    # the whole package without --confcutdir, so tests/fault_injection/conftest.py is loaded too
    # late for this option to be recognized there; this copy keeps the default run working, while
    # the fault_injection one still covers --confcutdir=tests/fault_injection invocations.
    parser.addoption(
        "--regional-routing-worker", action="store_true",
        help="Internal: set by _regional_routing.isolate() when it starts a worker process",
    )


def pytest_sessionstart(session):  # pylint: disable=unused-argument
    if os.environ.get("COSMOS_REQUIRE_TEST_PROBES") == "1":
        from azure.cosmos import _rust

        if not all(callable(getattr(_rust, name, None)) for name in _PROBE_FUNCTIONS):
            raise pytest.UsageError("This test lane requires a package built with --features test-probes.")


@pytest.fixture
def credential_owner_loop():
    """Provide a running event loop on its own thread, owned by the test, for blocking credential tests."""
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


def pytest_collection_finish(session):
    """Create the shared database and containers, unless no selected test needs them.

    Unit tests (files named ``*_unit.py``) and customer wheel tests need no account. Gateway V2 tests
    create their own database, so the shared resources are skipped when only those tests are selected.
    """
    global cosmos_sync_client  # pylint: disable=global-statement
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
    config = test_config.TestConfig
    cosmos_sync_client = CosmosSyncClient(config.host, config.masterKey)
    config.get_account_info()
    config.create_database_if_not_exist(cosmos_sync_client)
    config.create_single_partition_container_if_not_exist(cosmos_sync_client)
    config.create_multi_partition_container_if_not_exist(cosmos_sync_client)
    config.create_single_partition_prefix_pk_container_if_not_exist(cosmos_sync_client)
    config.create_multi_partition_prefix_pk_container_if_not_exist(cosmos_sync_client)
    resources.wait_for_shared_containers_in_regions()
    if config.data_auth_mode == "aad" and not config.is_emulator:
        marker = session.config.option.markexpr
        if marker in ("cosmosAADCircuitBreaker", "cosmosAADCircuitBreakerMultiRegion"):
            resources.wait_for_aad_reads(point_read_only=marker == "cosmosAADCircuitBreakerMultiRegion")


def pytest_sessionfinish(session, exitstatus):  # pylint: disable=unused-argument
    global cosmos_sync_client  # pylint: disable=global-statement
    client, cosmos_sync_client = cosmos_sync_client, None
    if client is not None:
        try:
            test_config.TestConfig.try_delete_database(client)
        finally:
            client.close()