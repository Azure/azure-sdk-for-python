# pylint: disable=line-too-long,useless-suppression,redefined-outer-name
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Offline tests that the voice WebSocket clients never follow handshake redirects.

Loopback servers stand in for the Foundry project endpoint, so these tests exercise the real
``websockets`` and ``aiohttp`` transports without a live service or recordings.
"""

import datetime
import ipaddress
import ssl
import threading

import pytest
from azure.core.credentials import AccessToken
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from websockets.sync.server import serve

from azure.ai.projects import AIProjectClient
from azure.ai.projects.aio import AIProjectClient as AsyncAIProjectClient

_TOKEN = "fake-token"
_API_KEY = "fake-api-key"
_REDIRECT_STATUSES = [301, 302, 303, 307, 308]
_TARGETS = ["same-origin", "cross-origin-tls", "cross-origin-plaintext"]


class _FakeCredential:
    def get_token(self, *scopes, **kwargs):  # pylint: disable=unused-argument
        return AccessToken(_TOKEN, 9_999_999_999)


class _AsyncFakeCredential:
    async def get_token(self, *scopes, **kwargs):  # pylint: disable=unused-argument
        return AccessToken(_TOKEN, 9_999_999_999)


def _tls_contexts(directory):
    """Create server and client TLS contexts for a throwaway 127.0.0.1 certificate."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    key_id = x509.SubjectKeyIdentifier.from_public_key(key.public_key())
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(key_id, critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(key_id), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path = directory / "cert.pem"
    key_path = directory / "key.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert_path, key_path)
    # TLS 1.3 session tickets can race with the websockets threading client's handshake read and stall
    # it until the open timeout; the tests don't resume sessions, so don't send them.
    server_context.num_tickets = 0
    client_context = ssl.create_default_context()
    client_context.load_verify_locations(cert_path)
    return server_context, client_context


class _Server:
    """WebSocket server on a background thread that records handshakes and can answer with a redirect."""

    def __init__(self, ssl_context=None):
        self.requests = []
        self.redirect = None
        self._server = serve(self._handle, "127.0.0.1", 0, ssl=ssl_context, process_request=self._process_request)
        self.port = self._server.socket.getsockname()[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def _process_request(self, connection, request):
        self.requests.append(request)
        if self.redirect is None:
            return None
        status, location = self.redirect
        response = connection.respond(status, "")
        response.headers["Location"] = location
        return response

    @staticmethod
    def _handle(websocket):
        for _ in websocket:
            pass

    def close(self):
        self._server.shutdown()
        self._thread.join()


class _Loopback:
    """A TLS stand-in for the project endpoint, plus TLS and plaintext servers on other origins."""

    def __init__(self, directory):
        server_context, self.client_context = _tls_contexts(directory)
        self.source = _Server(server_context)
        self.targets = {
            "cross-origin-tls": _Server(server_context),
            "cross-origin-plaintext": _Server(),
        }

    @property
    def endpoint(self):
        return f"https://127.0.0.1:{self.source.port}/api/projects/fake-project"

    def reset(self):
        for server in (self.source, *self.targets.values()):
            server.requests.clear()
            server.redirect = None

    def redirect_to(self, target, status, *, is_async):
        if target == "same-origin":
            location = "/redirected"
        else:
            secure = target == "cross-origin-tls"
            # aiohttp follows http(s) redirect URLs, while websockets follows ws(s) ones.
            scheme = ("https" if secure else "http") if is_async else ("wss" if secure else "ws")
            location = f"{scheme}://127.0.0.1:{self.targets[target].port}/redirected"
        self.source.redirect = (status, location)

    def connect_options(self):
        return {"agent_name": "fake-agent", "extra_headers": {"api-key": _API_KEY}, "ssl": self.client_context}

    def assert_only_initial_handshake(self, protocol):
        assert len(self.source.requests) == 1
        request = self.source.requests[0]
        route = "/protocols/voice/live/sessions" if protocol == "live" else "/protocols/voice"
        assert request.path.split("?", 1)[0].endswith(route)
        assert request.headers["Authorization"] == f"Bearer {_TOKEN}"
        assert request.headers["api-key"] == _API_KEY
        for server in self.targets.values():
            assert server.requests == []

    def close(self):
        for server in (self.source, *self.targets.values()):
            server.close()


@pytest.fixture(scope="module")
def _module_loopback(tmp_path_factory):
    loopback = _Loopback(tmp_path_factory.mktemp("tls"))
    try:
        yield loopback
    finally:
        loopback.close()


@pytest.fixture
def loopback(_module_loopback, monkeypatch):
    # websockets honors system proxy settings by default; keep handshakes on the loopback interface.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    _module_loopback.reset()
    return _module_loopback


def _connect(loopback, protocol):
    with AIProjectClient(endpoint=loopback.endpoint, credential=_FakeCredential()) as client:
        voice_agents = client.beta.voice_agents if protocol == "live" else client.voice_agents
        with getattr(voice_agents, protocol).connect(**loopback.connect_options()) as connection:
            connection.send({"type": "session.update"})


async def _connect_async(loopback, protocol):
    async with AsyncAIProjectClient(endpoint=loopback.endpoint, credential=_AsyncFakeCredential()) as client:
        voice_agents = client.beta.voice_agents if protocol == "live" else client.voice_agents
        async with getattr(voice_agents, protocol).connect(**loopback.connect_options()) as connection:
            await connection.send({"type": "session.update"})


@pytest.mark.parametrize("status", _REDIRECT_STATUSES)
@pytest.mark.parametrize("target", _TARGETS)
@pytest.mark.parametrize("protocol", ["realtime", "live"])
def test_sync_handshake_redirect_is_not_followed(loopback, protocol, target, status):
    loopback.redirect_to(target, status, is_async=False)

    with pytest.raises(ConnectionError, match=rf"WebSocket redirects are not supported \(HTTP {status}\)"):
        _connect(loopback, protocol)

    loopback.assert_only_initial_handshake(protocol)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", _REDIRECT_STATUSES)
@pytest.mark.parametrize("target", _TARGETS)
@pytest.mark.parametrize("protocol", ["realtime", "live"])
async def test_async_handshake_redirect_is_not_followed(loopback, protocol, target, status):
    loopback.redirect_to(target, status, is_async=True)

    with pytest.raises(ConnectionError, match=rf"WebSocket redirects are not supported \(HTTP {status}\)"):
        await _connect_async(loopback, protocol)

    loopback.assert_only_initial_handshake(protocol)


@pytest.mark.parametrize("protocol", ["realtime", "live"])
def test_sync_handshake_without_redirect_connects(loopback, protocol):
    _connect(loopback, protocol)

    loopback.assert_only_initial_handshake(protocol)


@pytest.mark.asyncio
@pytest.mark.parametrize("protocol", ["realtime", "live"])
async def test_async_handshake_without_redirect_connects(loopback, protocol):
    await _connect_async(loopback, protocol)

    loopback.assert_only_initial_handshake(protocol)
