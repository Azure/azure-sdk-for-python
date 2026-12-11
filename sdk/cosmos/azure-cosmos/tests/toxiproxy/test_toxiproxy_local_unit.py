# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for the Toxiproxy setup: server install, endpoint checks and the proxy fixture."""

import hashlib
import io
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from _fault_evidence import assert_fields
from toxiproxy import _toxiproxy_config
from toxiproxy._toxiproxy_config import validate_endpoint


def test_resource_fixture_is_shared_between_fault_suites():
    from config.fault_resources import owned_target
    from fault_injection import conftest as driver_fixtures
    from toxiproxy import conftest as proxy_fixtures

    assert driver_fixtures.owned_target is owned_target
    assert proxy_fixtures.owned_target is owned_target
    assert not hasattr(driver_fixtures, "proxy_route")


@pytest.mark.parametrize("valid", [False, True])
def test_server_install_checks_hash_before_publishing_executable(tmp_path, monkeypatch, valid):
    content = b"controlled executable bytes"
    expected = hashlib.sha256(content if valid else b"different release").hexdigest()
    monkeypatch.setattr(_toxiproxy_config, "SERVER_SHA256", expected)
    download = Mock(return_value=io.BytesIO(content))
    monkeypatch.setattr(_toxiproxy_config, "urlopen", download)
    path = tmp_path / "tools" / "server.exe"
    if valid:
        assert _toxiproxy_config.install_server(path) == path
        assert path.read_bytes() == content
        assert _toxiproxy_config.install_server(path) == path
    else:
        with pytest.raises(ValueError, match="checksum"):
            _toxiproxy_config.install_server(path)
        assert not path.exists()
    download.assert_called_once_with(_toxiproxy_config.SERVER_URL, timeout=60)
    assert list(path.parent.iterdir()) == ([path] if valid else [])


def test_server_install_does_not_replace_an_unverified_existing_file(tmp_path, monkeypatch):
    path = tmp_path / "server.exe"
    path.write_bytes(b"not the requested release")
    download = Mock()
    monkeypatch.setattr(_toxiproxy_config, "urlopen", download)
    with pytest.raises(ValueError, match="checksum"):
        _toxiproxy_config.install_server(path)
    download.assert_not_called()
    assert path.read_bytes() == b"not the requested release"



def test_proxy_fixture_rejects_remote_endpoint_before_startup(tmp_path, monkeypatch):
    from toxiproxy import conftest as fixtures

    start = Mock()
    request = SimpleNamespace(param="plain", addfinalizer=Mock())
    monkeypatch.setenv("ACCOUNT_HOST", "https://example.documents.azure.com/")
    monkeypatch.setattr("toxiproxy._toxiproxy.OwnedProxy", start)
    with pytest.raises(ValueError, match="loopback"):
        fixtures.proxy_route.__wrapped__(tmp_path, request, monkeypatch)
    start.assert_not_called()
    request.addfinalizer.assert_not_called()


def test_proxy_fixture_starts_proxy_and_tunnel(tmp_path, monkeypatch):
    from toxiproxy import conftest as fixtures

    monkeypatch.setenv("ACCOUNT_HOST", "https://localhost:8081/")
    proxy = Mock(sdk_endpoint="127.0.0.1:19081")
    tunnel = Mock(proxy_url="http://127.0.0.1:19082")
    monkeypatch.setattr("toxiproxy._toxiproxy.OwnedProxy", Mock(return_value=proxy))
    monkeypatch.setattr("toxiproxy._connect_tunnel.ConnectTunnel", Mock(return_value=tunnel))
    configure = Mock()
    monkeypatch.setattr("toxiproxy._connect_tunnel.configure_proxy_environment", configure)
    request = SimpleNamespace(param="plain", addfinalizer=Mock())
    assert fixtures.proxy_route.__wrapped__(tmp_path, request, monkeypatch) is proxy
    proxy.start.assert_called_once_with()
    tunnel.start.assert_called_once_with()
    configure.assert_called_once_with(monkeypatch, tunnel)


@pytest.mark.parametrize("endpoint", ["https://localhost:8081/", "https://127.0.0.1:8081"])
def test_endpoint_check_accepts_only_loopback(endpoint):
    validate_endpoint(endpoint)


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.documents.azure.com/",
        "http://localhost:8081/",
        "https://localhost:8081/path",
        "https://localhost:8081/?x=1",
        "https://localhost:8081/#x",
        "https://user@localhost:8081/",
        "https://localhost:0/",
    ],
)
def test_endpoint_check_rejects_unsafe_endpoint(endpoint):
    with pytest.raises(ValueError):
        validate_endpoint(endpoint)


@pytest.mark.parametrize("counter", [0, 2])
def test_stored_increment_rejects_missing_or_duplicate_application(counter):
    with pytest.raises(AssertionError):
        assert_fields(
            {"refund_attempts": counter, "receipt": "full"},
            {"refund_attempts": 1, "receipt": "full"},
        )


def test_stored_write_rejects_partial_receipt():
    with pytest.raises(AssertionError):
        assert_fields(
            {"refund_attempts": 1, "receipt": "par"},
            {"refund_attempts": 1, "receipt": "partial"},
        )

