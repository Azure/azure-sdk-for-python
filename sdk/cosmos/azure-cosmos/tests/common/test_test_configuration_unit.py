# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks for the shared test setup.

Covers how test clients are created, how the shared test databases and containers
are created and cleaned up, and which tests are collected by default.
"""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from azure.core.exceptions import ClientAuthenticationError
from azure.cosmos import exceptions
from common._rust_checks import assert_gateway_v2_read
from common.sdk_subprocess import sdk_python_command
from config import clients, resources
from config.settings import TestSettings, check_gateway_v2_account, unique_database_id


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("account_host, key", [
    (None, "dummy"),
    ("https://localhost:8081/", "dummy"),
    ("https://rust-migration-eastus.documents.azure.com.example.org", "dummy"),
    ("https://rust-migration-eastus.documents.azure.com/", ""),
])
def test_gateway_v2_rejects_missing_or_wrong_target_rust(monkeypatch, account_host, key):
    if account_host is None:
        monkeypatch.delenv("ACCOUNT_HOST", raising=False)
    else:
        monkeypatch.setenv("ACCOUNT_HOST", account_host)
    monkeypatch.setenv("ACCOUNT_KEY", key)
    with pytest.raises(ValueError, match="Gateway V2 live tests require"):
        check_gateway_v2_account(account_host or "https://localhost:8081/")


@pytest.mark.parametrize("summary", [
    "",
    "transports=[metadata/gateway]",
    "transports=[data_plane/gateway]",
    "transports=[data_plane/gateway_v2,data_plane/gateway]",
])
def test_gateway_v2_rejects_unproven_read_rust(summary):
    with pytest.raises(AssertionError, match="transport"):
        assert_gateway_v2_read({"x-ms-cosmos-sdk-diagnostics": summary})


def test_gateway_v2_allows_metadata_lookup_before_read_rust():
    assert_gateway_v2_read({
        "x-ms-cosmos-sdk-diagnostics": "transports=[metadata/gateway,data_plane/gateway_v2]"
    })


@pytest.mark.parametrize("include_old_path", [False, True], ids=["default", "include-legacy-tests"])
@pytest.mark.parametrize("operation,fixture,test_name", [
    ("replace", "replace_case", "target_forms_replace_container_in_own_database"),
    ("read", "read_case", "metadata_flags_and_none_timeout_keep_request_path"),
])
def test_old_path_cases_run_only_with_include_flag_rust(include_old_path, operation, fixture, test_name):
    """Old request path cases are collected only with --include-legacy-tests.

    Runs pytest in a child process on the replace and read container tests and
    checks which sync and async cases were picked.
    """
    code = f"""
import pytest

class CheckSelection:
    def pytest_collection_finish(self, session):
        selected = {{
            (item.callspec.params["delete_case"], item.callspec.params[{fixture!r}])
            for item in session.items
        }}
        expected = {{("sync", False), ("async", False)}}
        if {include_old_path!r}:
            expected |= {{("sync", True), ("async", True)}}
        assert selected == expected

raise SystemExit(pytest.main([
    "tests/common/test_{operation}_container_backend_unit.py",
    "-k", {test_name!r},
    "-q", "-p", "no:cacheprovider",
    *{["--include-legacy-tests"] if include_old_path else []!r},
], plugins=[CheckSelection()]))
"""
    result = subprocess.run(
        sdk_python_command(code), cwd=ROOT, capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("signed_in", [False, True])
def test_aad_lazy_init_setup_skips_when_not_signed_in_rust(monkeypatch, async_mode, signed_in):
    """The AAD lazy-init tests skip setup when there is no Azure sign-in.

    When sign-in works, setUp keeps the credential. When it fails, setUp skips the
    test instead of failing it.
    """
    surface, suffix = ("aio", "_async") if async_mode else ("sync", "")
    path = ROOT / "tests" / "semantic_rerank" / surface / f"test_aad_inference_service_lazy_init{suffix}.py"
    spec = importlib.util.spec_from_file_location("_aad_lazy_init_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    owner = getattr(module, "TestAADInferenceServiceLazyInit" + ("Async" if async_mode else ""))
    monkeypatch.setattr(owner, "configs", SimpleNamespace(is_emulator=False))
    credential = Mock()
    if not signed_in:
        credential.get_token.side_effect = ClientAuthenticationError(message="Not signed in")
    factory = Mock(return_value=credential)
    monkeypatch.setattr(module.clients, "_aad_credential", factory)
    case = owner("test_aad_client_construction_without_inference_endpoint_rust")
    if signed_in:
        case.setUp()
        assert case.credential is credential
    else:
        with pytest.raises(pytest.skip.Exception, match="environment-gap: no Azure sign-in"):
            case.setUp()
    credential.get_token.assert_called_once_with("https://cosmos.azure.com/.default")
    factory.assert_any_call(async_mode)


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("auth", ["key", "aad"])
@pytest.mark.parametrize("endpoint", [None, "https://regional.example.invalid/"])
def test_client_factory_uses_current_path_and_chosen_auth_rust(monkeypatch, async_mode, auth, endpoint):
    """The data client factories use the current request path and the chosen auth.

    Key auth passes the account key; AAD auth passes a credential. An explicit
    endpoint replaces the configured one. No database is created.
    """
    settings = SimpleNamespace(
        host="https://account.example.invalid/", masterKey="test-key", data_auth_mode=auth, is_emulator=False
    )
    credential = object()
    credential_factory = Mock(return_value=credential)
    monkeypatch.setattr(clients, "_aad_credential", credential_factory)
    constructor = Mock()
    monkeypatch.setattr(clients, "AsyncCosmosClient" if async_mode else "CosmosClient", constructor)
    factory = clients.create_data_client_async_for_endpoint if async_mode else clients.create_data_client_for_endpoint
    result = factory(endpoint, settings=settings, no_response_on_write=True)
    constructor.assert_called_once_with(
        endpoint or settings.host,
        credential if auth == "aad" else "test-key",
        no_response_on_write=True,
        _backend="rust",
    )
    assert result is constructor.return_value
    result.create_database.assert_not_called()
    if auth == "aad":
        credential_factory.assert_called_once_with(async_mode)
    else:
        credential_factory.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True])
def test_emulator_uses_key_even_in_aad_mode_rust(monkeypatch, async_mode):
    """Against the emulator, the data client uses the key even in AAD mode."""
    settings = SimpleNamespace(host="local", masterKey="test-key", data_auth_mode="aad", is_emulator=True)
    credentials = Mock(side_effect=AssertionError("must not acquire an AAD credential"))
    monkeypatch.setattr(clients, "_aad_credential", credentials)
    constructor = Mock()
    monkeypatch.setattr(clients, "AsyncCosmosClient" if async_mode else "CosmosClient", constructor)
    factory = clients.create_data_client_async if async_mode else clients.create_data_client
    factory(settings=settings)
    constructor.assert_called_once_with("local", "test-key", _backend="rust")


def test_setup_uses_key_auth_and_never_falls_back_rust(monkeypatch):
    """The setup client always uses the key and raises client creation errors as is."""
    constructor = Mock(side_effect=RuntimeError("client unavailable"))
    monkeypatch.setattr(clients, "CosmosClient", constructor)
    settings = SimpleNamespace(host="local", masterKey="test-key", data_auth_mode="aad")
    with pytest.raises(RuntimeError, match="client unavailable"):
        clients.create_setup_client(settings=settings)
    constructor.assert_called_once_with("local", "test-key", _backend="rust")


def test_explicit_request_path_choice_is_passed_through_rust(monkeypatch):
    """An explicit _backend choice given by the caller is passed to the client."""
    constructor = Mock()
    monkeypatch.setattr(clients, "CosmosClient", constructor)
    clients.create_data_client(_backend="core-python")
    assert constructor.call_args.kwargs["_backend"] == "core-python"


def test_invalid_authentication_mode_is_not_silently_key_auth_rust():
    """An unknown COSMOS_TEST_DATA_AUTH_MODE raises an error instead of using the key.
    """
    settings = SimpleNamespace(data_auth_mode="unknown")
    with pytest.raises(ValueError, match="Unknown COSMOS_TEST_DATA_AUTH_MODE"):
        clients.create_data_client_for_endpoint("local", settings=settings)


def test_original_config_inherits_one_set_of_resource_identifiers_rust():
    """The original TestConfig reuses the shared resource ids instead of its own
    copies.
    """
    import test_config

    assert issubclass(test_config.TestConfig, TestSettings)
    for name in (
        "TEST_DATABASE_ID", "TEST_SINGLE_PARTITION_CONTAINER_ID", "TEST_MULTI_PARTITION_CONTAINER_ID",
        "TEST_SINGLE_PARTITION_PREFIX_PK_CONTAINER_ID", "TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID",
        "TEST_CONTAINER_PREFIX_PARTITION_KEY_PATH",
    ):
        assert name not in test_config.TestConfig.__dict__
        assert getattr(test_config.TestConfig, name) is getattr(TestSettings, name)
    assert test_config.unique_database_id is unique_database_id
    assert unique_database_id("one") != unique_database_id("one")


@pytest.mark.parametrize("helper,id_name,throughput_name,paths", [
    ("create_single_partition_container_if_not_exist", "TEST_SINGLE_PARTITION_CONTAINER_ID",
     "THROUGHPUT_FOR_1_PARTITION", ["/pk"]),
    ("create_multi_partition_container_if_not_exist", "TEST_MULTI_PARTITION_CONTAINER_ID",
     "THROUGHPUT_FOR_5_PARTITIONS", ["/pk"]),
    ("create_single_partition_prefix_pk_container_if_not_exist", "TEST_SINGLE_PARTITION_PREFIX_PK_CONTAINER_ID",
     "THROUGHPUT_FOR_1_PARTITION", ["/pk1", "/pk2"]),
    ("create_multi_partition_prefix_pk_container_if_not_exist", "TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID",
     "THROUGHPUT_FOR_5_PARTITIONS", ["/pk1", "/pk2"]),
])
def test_resource_helpers_use_supplied_client_and_shared_settings_rust(helper, id_name, throughput_name, paths):
    """Each container helper uses the given client and the shared ids and throughput."""
    client = Mock()
    result = getattr(resources, helper)(client)
    client.create_database_if_not_exists.assert_called_once_with(
        TestSettings.TEST_DATABASE_ID, offer_throughput=TestSettings.THROUGHPUT_FOR_1_PARTITION
    )
    create = client.create_database_if_not_exists.return_value.create_container_if_not_exists
    assert create.call_args.kwargs["id"] == getattr(TestSettings, id_name)
    assert create.call_args.kwargs["offer_throughput"] == getattr(TestSettings, throughput_name)
    assert create.call_args.kwargs["partition_key"]["paths"] == paths
    assert result is create.return_value


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409])
def test_setup_retries_do_not_hide_permanent_errors_rust(monkeypatch, status):
    """Setup calls do not retry errors that will not go away, such as 404 or 409."""
    error = exceptions.CosmosHttpResponseError(status_code=status, message="test")
    operation = Mock(side_effect=error)
    sleep = Mock()
    monkeypatch.setattr(resources.time, "sleep", sleep)
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        resources.retry_control_plane(operation)
    assert caught.value is error
    operation.assert_called_once_with()
    sleep.assert_not_called()


def test_transient_setup_retry_is_bounded_rust(monkeypatch):
    """Setup calls retry temporary errors such as 429 only up to the attempt limit."""
    error = exceptions.CosmosHttpResponseError(status_code=429, message="test")
    monkeypatch.setattr(resources, "CONTROL_PLANE_MAX_ATTEMPTS", 3)
    sleep = Mock()
    monkeypatch.setattr(resources.time, "sleep", sleep)
    operation = Mock(side_effect=error)
    with pytest.raises(exceptions.CosmosHttpResponseError):
        resources.retry_control_plane(operation)
    assert operation.call_count == 3
    assert sleep.call_count == 2


@pytest.mark.parametrize("status", [404, 403])
def test_cleanup_ignores_only_already_deleted_database_rust(status):
    """Cleanup ignores a database that is already gone (404) but raises other errors."""
    client = Mock()
    client.delete_database.side_effect = exceptions.CosmosHttpResponseError(status_code=status, message="test")
    if status == 404:
        resources.try_delete_database_with_id(client, "owned-db")
    else:
        with pytest.raises(exceptions.CosmosHttpResponseError):
            resources.try_delete_database_with_id(client, "owned-db")
    client.delete_database.assert_called_once_with("owned-db")


@pytest.fixture
def setup_module_under_test():
    """Load a fresh copy of tests/conftest.py so its setup hooks can be called
    directly.
    """
    spec = importlib.util.spec_from_file_location("_configuration_setup", ROOT / "tests" / "conftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("failure", [None, "database", "container", "cleanup"])
def test_setup_cleanup_closes_client_even_after_partial_failure_rust(monkeypatch, setup_module_under_test, failure):
    """The setup client is always closed, even if setup or cleanup fails part way.

    The database is deleted only if it was created.
    """
    setup = setup_module_under_test
    client = Mock()
    monkeypatch.setattr(setup.clients, "create_setup_client", Mock(return_value=client))
    fake_resources = Mock()
    monkeypatch.setattr(setup, "resources", fake_resources)
    session = SimpleNamespace(
        config=SimpleNamespace(option=SimpleNamespace(collectonly=False, continue_on_collection_errors=False)),
        testsfailed=0, items=[SimpleNamespace(path=Path("test_live.py"), get_closest_marker=Mock(return_value=None))],
    )
    if failure in ("database", "container"):
        failing_call = (
            fake_resources.create_database_if_not_exist if failure == "database"
            else fake_resources.create_multi_partition_container_if_not_exist
        )
        failing_call.side_effect = RuntimeError(f"{failure} failed")
        with pytest.raises(RuntimeError, match=f"{failure} failed"):
            setup.pytest_collection_finish(session)
    else:
        setup.pytest_collection_finish(session)
    setup.clients.create_setup_client.assert_called_once_with()
    assert setup._live_resources_initialized is (failure != "database")
    if failure == "cleanup":
        fake_resources.try_delete_database.side_effect = RuntimeError("cleanup failed")
        with pytest.raises(RuntimeError, match="cleanup failed"):
            setup.pytest_sessionfinish(session, 1)
    else:
        setup.pytest_sessionfinish(session, 0)
    if failure == "database":
        fake_resources.try_delete_database.assert_not_called()
    else:
        fake_resources.try_delete_database.assert_called_once_with(client)
    client.close.assert_called_once_with()
    assert setup.cosmos_sync_client is None
    assert not setup._live_resources_initialized
    setup.pytest_unconfigure(None)
    client.close.assert_called_once_with()


@pytest.mark.parametrize("include_old_path", [False, True])
def test_original_account_lookup_only_runs_for_selected_originals_rust(
    monkeypatch, setup_module_under_test, include_old_path,
):
    """The original account lookup runs only when an original test using it is
    selected.

    It also needs --include-legacy-tests.
    """
    old_config = SimpleNamespace(TestConfig=object(), initialize_legacy_account_info=Mock())
    monkeypatch.setitem(sys.modules, "test_config", old_config)
    selected = SimpleNamespace(module=SimpleNamespace())
    session = SimpleNamespace(
        items=[selected],
        config=SimpleNamespace(option=SimpleNamespace(include_legacy_tests=include_old_path)),
    )
    setup_module_under_test._initialize_legacy_account_info(session)
    old_config.initialize_legacy_account_info.assert_not_called()
    selected.module.test_config = old_config
    setup_module_under_test._initialize_legacy_account_info(session)
    if include_old_path:
        old_config.initialize_legacy_account_info.assert_called_once_with()
    else:
        old_config.initialize_legacy_account_info.assert_not_called()


def test_original_resource_methods_use_subclass_overrides_rust(monkeypatch):
    """The original TestConfig helpers pass the subclass, so its overrides are used."""
    import test_config

    class LocalConfig(test_config.TestConfig):
        TEST_DATABASE_ID = "owned-override"

    create = Mock()
    monkeypatch.setattr(resources, "create_database_if_not_exist", create)
    client = object()
    LocalConfig.create_database_if_not_exist(client)
    create.assert_called_once_with(client, settings=LocalConfig)


def test_settings_import_does_not_load_sdk_or_create_credentials_rust(tmp_path):
    """Importing the shared test settings does not import the SDK or old test config."""
    code = """
import sys
from config.settings import TestSettings
assert 'azure.cosmos' not in sys.modules
assert 'devtools_testutils.azure_recorded_testcase' not in sys.modules
assert 'test_config' not in sys.modules
assert TestSettings.TEST_DATABASE_ID
"""
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "tests"))
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env=environment,
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_sdk_subprocess_preserves_package_with_shadowing_checkout_rust(tmp_path):
    """Child processes import the installed SDK even if another azure/cosmos is on the
    path.
    """
    import azure.cosmos
    from azure.cosmos import _rust

    shadow = tmp_path / "azure" / "cosmos"
    shadow.mkdir(parents=True)
    (shadow / "__init__.py").write_text(
        "raise AssertionError('Subprocess imported the shadow SDK')\n", encoding="utf-8"
    )
    code = """
from pathlib import Path
import azure.cosmos
from azure.cosmos import _rust
from common import sdk_subprocess
assert Path(azure.cosmos.__file__).resolve() == Path(sys.argv[1])
assert Path(_rust.__file__).resolve() == Path(sys.argv[2])
assert Path(sdk_subprocess.__file__).resolve() == Path(sys.argv[3])
"""
    result = subprocess.run(
        sdk_python_command(
            code, str(Path(azure.cosmos.__file__).resolve()), str(Path(_rust.__file__).resolve()),
            str(Path(__file__).with_name("sdk_subprocess.py").resolve()),
        ),
        cwd=tmp_path, env=dict(os.environ, PYTHONPATH=str(tmp_path)),
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("selections,blocked", [
    ([
        "tests/create_item", "tests/execute_item_batch", "tests/from_connection_string",
        "tests/get_database_client", "tests/list_databases", "tests/query_databases",
        "tests/query_items", "tests/response_hook",
    ], ("test_config",)),
    (["tests/fault_injection", "tests/toxiproxy"], (
        "test_config", "_client_transport", "_fault_injection_transport",
    )),
])
def test_maintained_copies_collect_without_original_configuration_rust(tmp_path, selections, blocked):
    """The maintained test folders collect without importing the original test setup."""
    code = f"""
import importlib.abc
import sys

class BlockOldConfig(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in {blocked!r}:
            raise AssertionError('Maintained tests imported old test setup: ' + fullname)

sys.meta_path.insert(0, BlockOldConfig())
import pytest
result = pytest.main([
    '--collect-only', '-q', '-p', 'no:cacheprovider',
    *{selections!r},
])
assert not set({blocked!r}).intersection(sys.modules)
raise SystemExit(result)
"""
    result = subprocess.run(
        sdk_python_command(code), cwd=ROOT,
        capture_output=True, text=True, timeout=90, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
