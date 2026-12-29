# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for finding the query-planning library that a wheel can carry.

A wheel can include the query-planning library in azure/cosmos/.libs. Before the
first operation, the SDK points AZURE_COSMOS_QUERYPLANINTEROP_DIR at that folder
so cross-partition queries can be planned on the client. A value the user set
always wins. These tests use fake modules and folders and need no account."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from azure.cosmos import documents
from azure.cosmos._backend import item_client

ENV = "AZURE_COSMOS_QUERYPLANINTEROP_DIR"


@pytest.fixture
def unset_query_plan_directory(monkeypatch):
    # Setting then deleting makes monkeypatch restore the original value even when
    # the SDK, rather than monkeypatch, sets the variable during the test.
    monkeypatch.setenv(ENV, "")
    monkeypatch.delenv(ENV)


@pytest.fixture
def fake_extension(unset_query_plan_directory):
    return SimpleNamespace(__file__=str(Path(__file__).with_name("_rust.pyd")))


def test_import_does_not_set_query_plan_directory(tmp_path):
    """Importing the SDK does not set the variable, even when a .libs folder exists.
    Runs in a new Python process, so modules this test run already loaded do not matter."""
    package_directory = tmp_path / "azure" / "cosmos"
    (package_directory / ".libs").mkdir(parents=True)
    script = textwrap.dedent(
        f"""
        import os
        import sys
        import types

        os.environ.pop({ENV!r}, None)
        fake_extension = types.ModuleType("azure.cosmos._rust")
        fake_extension.__file__ = {str(package_directory / "_rust.pyd")!r}
        sys.modules["azure.cosmos._rust"] = fake_extension

        import azure.cosmos
        import azure.cosmos.aio
        import azure.cosmos._backend.item_client

        assert {ENV!r} not in os.environ
        """
    )
    package_root = str(Path(__file__).resolve().parents[2])
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(
        path for path in (package_root, os.environ.get("PYTHONPATH")) if path))
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, env=environment,
        capture_output=True, text=True, check=False, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("found", [True, False])
def test_query_plan_directory_discovered_only_when_client_starts(fake_extension, found, monkeypatch):
    """Creating a client does not look for the .libs folder. The first operation looks
    once and sets the variable before the extension starts, and later operations
    do not look again."""
    expected = Path(fake_extension.__file__).resolve().parent / ".libs"
    probe = Mock(return_value=found)
    monkeypatch.setattr(Path, "is_dir", lambda path: probe(path))
    monkeypatch.setitem(sys.modules, "azure.cosmos._rust", fake_extension)
    monkeypatch.setattr(item_client, "binding_settings_contract_error", lambda _: None)
    seen = []
    fake_extension.acquire_driver_handle = lambda *_: seen.append(os.environ.get(ENV)) or object()
    fake_extension.release_driver_handle = Mock()
    connection = SimpleNamespace(
        connection_policy=documents.ConnectionPolicy(), master_key="key", aad_credentials=None,
        url_connection="https://unused.invalid", availability_strategy=None,
    )
    client = item_client.ItemOperationClient({})
    try:
        probe.assert_not_called()
        assert ENV not in os.environ
        _, future = client._acquire(connection, None)
        handle = future.result(timeout=10)
        assert client._acquire(connection, None)[1].result(timeout=0) is handle
        probe.assert_called_once_with(expected)
        assert seen == [str(expected) if found else None]
    finally:
        client.close()


@pytest.mark.parametrize("override", ["chosen-directory", ""])
def test_explicit_query_plan_directory_is_not_probed(fake_extension, override, monkeypatch):
    """A value the user already set, even an empty one, is kept and the SDK does not
    look for the .libs folder."""
    monkeypatch.setenv(ENV, override)
    monkeypatch.setattr(Path, "resolve", lambda _: pytest.fail("Explicit directory must win"))
    item_client.configure_packaged_query_plan_interop(fake_extension)
    assert os.environ[ENV] == override


def test_query_plan_directory_keeps_override_set_during_discovery(fake_extension, monkeypatch):
    """If other code sets the variable while the SDK is looking for the folder, that
    value is kept."""
    def is_dir(_):
        os.environ[ENV] = "chosen-during-discovery"
        return True

    monkeypatch.setattr(Path, "is_dir", is_dir)
    item_client.configure_packaged_query_plan_interop(fake_extension)
    assert os.environ[ENV] == "chosen-during-discovery"


def test_query_plan_directory_discovery_error_warns_and_leaves_variable_unset(fake_extension, monkeypatch, caplog):
    """If the folder cannot be checked, the SDK logs a warning and leaves the variable
    unset instead of failing the operation."""
    def resolve(_):
        raise OSError("filesystem unavailable")

    monkeypatch.setattr(Path, "resolve", resolve)
    item_client.configure_packaged_query_plan_interop(fake_extension)
    assert ENV not in os.environ
    assert "could not configure local query planning" in caplog.text


@pytest.mark.usefixtures("unset_query_plan_directory")
def test_query_plan_directory_is_set_when_folder_exists(tmp_path):
    """With a real .libs folder next to the module, the variable points at it."""
    package_directory = tmp_path / "azure" / "cosmos"
    libs_directory = package_directory / ".libs"
    libs_directory.mkdir(parents=True)
    item_client.configure_packaged_query_plan_interop(
        SimpleNamespace(__file__=str(package_directory / "_rust.pyd")))
    assert os.environ[ENV] == str(libs_directory.resolve())


@pytest.mark.usefixtures("unset_query_plan_directory")
def test_query_plan_directory_is_not_set_when_folder_is_missing(tmp_path):
    """Without a .libs folder, the variable stays unset."""
    item_client.configure_packaged_query_plan_interop(
        SimpleNamespace(__file__=str(tmp_path / "azure" / "cosmos" / "_rust.pyd")))
    assert ENV not in os.environ
