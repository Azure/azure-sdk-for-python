# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
import copy
import gc
import io
import json
import weakref
from contextlib import AsyncExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import requests

from azure.core.credentials import AccessToken, TokenCredential
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.exceptions import HttpResponseError, ServiceRequestError
from azure.core.pipeline import AsyncPipeline, Pipeline
from azure.core.pipeline.policies import (
    AsyncHTTPPolicy,
    AsyncRetryPolicy,
    HttpLoggingPolicy,
    HTTPPolicy,
    NetworkTraceLoggingPolicy,
    RedirectPolicy,
    RetryPolicy,
    SansIOHTTPPolicy,
)
from azure.core.pipeline.policies import AsyncRedirectPolicy
from azure.core.pipeline.transport import (
    AsyncHttpResponse,
    AsyncHttpTransport,
    HttpRequest as LegacyHttpRequest,
    HttpResponse,
    HttpTransport,
    RequestsTransport,
)
from azure.core.rest import HttpRequest
from azure.core.rest import AsyncHttpResponse as RestAsyncHttpResponse
from azure.core.utils import case_insensitive_dict
from azure.mgmt.core.policies import (
    AsyncExternalEvaluationPolicy,
    ExternalEvaluationPolicy,
    PolicyTokenRequestContext,
    PolicyTokenAcquisitionError,
    create_policy_token_provider,
    create_async_policy_token_provider,
)
from azure.mgmt.core import ARMPipelineClient, AsyncARMPipelineClient


SUBSCRIPTION = "00000000-0000-0000-0000-000000000000"
URI = "https://management.azure.com/subscriptions/" + SUBSCRIPTION + "/resourceGroups/probe?api-version=2025-04-01"
HEADER = "x-ms-policy-external-evaluations"
TOKEN = "PoP offline-test-token"
DENIAL = {
    "error": {
        "code": "RequestDisallowedByPolicy",
        "message": "External evaluation required.",
        "additionalInfo": [
            {
                "type": "PolicyViolation",
                "info": {
                    "evaluationDetails": {
                        "missingPolicyTokenDetails": {"shouldDeny": True, "isChangeReferenceRequired": False}
                    }
                },
            }
        ],
    }
}


def acquisition_result(**overrides):
    return {
        "result": "Succeeded",
        "token": TOKEN,
        "results": [{"policyAction": "Allow"}],
        **overrides,
    }


class MemoryResponse(HttpResponse):
    def __init__(self, request, status, payload, headers=None):
        super().__init__(request, None)
        self.status_code = status
        self.headers = case_insensitive_dict({"Content-Type": "application/json", **(headers or {})})
        self.content_type = "application/json"
        self.reason = "Test"
        self._content = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")

    def body(self):
        return self._content


class MemoryAsyncResponse(AsyncHttpResponse):
    def __init__(self, request, status, payload, headers=None):
        super().__init__(request, None)
        self.status_code = status
        self.headers = case_insensitive_dict({"Content-Type": "application/json", **(headers or {})})
        self.content_type = "application/json"
        self.reason = "Test"
        self._content = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.closed = False
        self.loaded = False

    def body(self):
        return self._content

    async def load_body(self):
        self.loaded = True

    async def close(self):
        self.closed = True


class MemoryTransport(HttpTransport):
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def open(self):
        pass

    def close(self):
        pass

    def __exit__(self, *args):
        self.close()

    def send(self, request, **kwargs):
        body = request.content if isinstance(request, HttpRequest) else request.body
        self.calls.append((request.method, request.url, body, dict(request.headers), dict(kwargs)))
        status, payload, *headers = self.responses.pop(0)
        return MemoryResponse(request, status, payload, headers[0] if headers else None)


class MemoryAsyncTransport(AsyncHttpTransport):
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def open(self):
        pass

    async def close(self):
        pass

    async def __aexit__(self, *args):
        await self.close()

    async def send(self, request, **kwargs):
        body = request.content if isinstance(request, HttpRequest) else request.body
        self.calls.append((request.method, request.url, body, dict(request.headers), dict(kwargs)))
        status, payload, *headers = self.responses.pop(0)
        return MemoryAsyncResponse(request, status, payload, headers[0] if headers else None)


@pytest.fixture(params=["sync", "async"])
def run_flow(request):
    mode = request.param

    def run(
        http_request,
        responses=None,
        result=None,
        provider_error=None,
        extra_policies=None,
    ):
        contexts = []

        def provider(context):
            contexts.append(context)
            if provider_error is not None:
                raise provider_error
            return acquisition_result() if result is None else result

        responses = responses or [(403, DENIAL), (200, {})]
        if mode == "sync":
            transport = MemoryTransport(responses)
            policies = [
                ExternalEvaluationPolicy(provider),
                RedirectPolicy(),
                RetryPolicy(retry_backoff_factor=0),
            ]
            with Pipeline(transport, policies=policies + (extra_policies or [])) as pipeline:
                try:
                    response = pipeline.run(http_request)
                except HttpResponseError as error:
                    return transport.calls, contexts, error
            return transport.calls, contexts, response.http_response

        async def run_async():
            async def async_provider(context):
                await asyncio.sleep(0)
                return provider(context)

            transport = MemoryAsyncTransport(responses)
            policies = [
                AsyncExternalEvaluationPolicy(async_provider),
                AsyncRedirectPolicy(),
                AsyncRetryPolicy(retry_backoff_factor=0),
            ]
            async with AsyncPipeline(transport, policies=policies + (extra_policies or [])) as pipeline:
                try:
                    response = await pipeline.run(http_request)
                except HttpResponseError as error:
                    return transport.calls, contexts, error
            return transport.calls, contexts, response.http_response

        return asyncio.run(run_async())

    return run


@pytest.mark.parametrize("request_type", ["legacy", "rest"])
@pytest.mark.parametrize("method", ["PUT", "PATCH", "POST", "DELETE"])
@pytest.mark.parametrize(
    "body",
    [
        b'{\r\n  "value":1.00, "escaped":"\\u0061"\r\n}',
        '{"tags":{"unicode":"\u00e9"},"z":1,"a":2}'.encode("utf-8"),
    ],
)
def test_exact_bytes_and_headers(run_flow, request_type, method, body):
    headers = {"Content-Type": "application/json", "If-Match": '"etag"'}
    if request_type == "legacy":
        request = LegacyHttpRequest(method, URI, headers=headers, data=body)
    else:
        request = HttpRequest(method, URI, headers=headers, content=body)
    calls, contexts, response = run_flow(request)
    assert response.status_code == 200
    assert len(calls) == 2
    assert calls[0][:3] == calls[1][:3] == (method, URI, body)
    assert calls[1][3][HEADER] == TOKEN
    assert calls[1][3]["If-Match"] == '"etag"'
    assert calls[1][3]["Content-Length"] == str(len(body))
    assert contexts[0].subscription_id == SUBSCRIPTION
    assert b',"content":' + body in contexts[0].get_request_body()
    assert HEADER not in request.headers


@pytest.mark.parametrize("body", [None, b""])
def test_bodyless_delete(run_flow, body):
    calls, contexts, response = run_flow(HttpRequest("DELETE", URI, content=body))
    assert response.status_code == 200
    assert len(calls) == 2
    assert "content" not in json.loads(contexts[0].get_request_body())["operation"]
    assert not calls[1][2]


@pytest.mark.parametrize(
    "method,url,headers",
    [
        ("GET", URI, {}),
        ("HEAD", URI, {}),
        ("PUT", URI, {HEADER: "caller-token"}),
        (
            "PUT",
            "http://management.azure.com/subscriptions/" + SUBSCRIPTION + "/resourceGroups/example",
            {},
        ),
        (
            "POST",
            "https://management.azure.com/subscriptions/"
            + SUBSCRIPTION
            + "/providers/Microsoft.Authorization/acquirePolicyToken?api-version=2025-11-01",
            {},
        ),
    ],
)
def test_ineligible_requests_pass_through(run_flow, method, url, headers):
    calls, contexts, response = run_flow(HttpRequest(method, url, headers=headers), responses=[(403, DENIAL)])
    assert response.status_code == 403
    assert len(calls) == 1
    assert contexts == []


@pytest.mark.parametrize(
    "status,payload",
    [
        (200, {}),
        (403, {"error": {"code": "AuthorizationFailed"}}),
        (403, {"error": {"code": "RequestDisallowedByPolicy"}}),
        (403, b"not json"),
        (403, []),
        (
            403,
            {
                "error": {
                    "code": "RequestDisallowedByPolicy",
                    "additionalInfo": [None, {}],
                }
            },
        ),
    ],
)
def test_unrelated_responses_pass_through(run_flow, status, payload):
    calls, contexts, response = run_flow(HttpRequest("PUT", URI), responses=[(status, payload)])
    assert response.status_code == status
    assert len(calls) == 1
    assert contexts == []


def test_nested_hint(run_flow):
    denial = {"error": {"code": "RequestDisallowedByPolicy", "details": [DENIAL["error"]]}}
    calls, contexts, response = run_flow(HttpRequest("PUT", URI), responses=[(403, denial), (200, {})])
    assert response.status_code == 200
    assert len(contexts) == 1
    assert len(calls) == 2


def test_change_reference_required(run_flow):
    denial = copy.deepcopy(DENIAL)
    denial["error"]["additionalInfo"][0]["info"]["evaluationDetails"]["missingPolicyTokenDetails"][
        "isChangeReferenceRequired"
    ] = True
    calls, contexts, error = run_flow(HttpRequest("PUT", URI), responses=[(403, denial)])
    assert isinstance(error, HttpResponseError)
    assert error.status_code == 403
    assert "change reference" in str(error)
    assert len(calls) == 1
    assert contexts == []


@pytest.mark.parametrize(
    "body,content_type",
    [
        (io.BytesIO(b"{}"), "application/json"),
        (iter([b"{}"]), "application/json"),
        (b"not-json", "application/json"),
        (b"{}", "text/plain"),
        (b'"\xff"', "application/json"),
    ],
)
def test_unsupported_bodies_fail_explicitly(run_flow, body, content_type):
    calls, contexts, error = run_flow(HttpRequest("PUT", URI, content=body, headers={"Content-Type": content_type}))
    assert isinstance(error, HttpResponseError)
    assert error.status_code == 403
    assert len(calls) == 1
    assert contexts == []


@pytest.mark.parametrize(
    "result",
    [
        acquisition_result(result="Failed", token=None),
        acquisition_result(results=[{"policyAction": "Deny"}], token=None),
        acquisition_result(results=[{"policyAction": "Error"}], token=None),
        acquisition_result(token=""),
        acquisition_result(token=None),
        acquisition_result(token="PoP bad\r\nheader"),
    ],
)
def test_failed_evaluation_does_not_replay(run_flow, result):
    calls, contexts, error = run_flow(HttpRequest("PUT", URI), result=result)
    assert isinstance(error, HttpResponseError)
    assert error.status_code == 403
    assert error.error.code == "RequestDisallowedByPolicy"
    assert len(calls) == len(contexts) == 1
    assert TOKEN not in str(error)


def test_provider_error_preserves_original_denial(run_flow):
    failure = ServiceRequestError("offline provider failed")
    calls, contexts, error = run_flow(HttpRequest("PUT", URI), provider_error=failure)
    assert isinstance(error, HttpResponseError)
    assert error.status_code == 403
    assert error.__cause__ is failure
    assert len(calls) == len(contexts) == 1


def test_second_denial_does_not_loop(run_flow):
    calls, contexts, response = run_flow(HttpRequest("POST", URI), responses=[(403, DENIAL), (403, DENIAL)])
    assert response.status_code == 403
    assert len(calls) == 2
    assert len(contexts) == 1


def test_replay_reuses_standard_retry(run_flow):
    calls, contexts, response = run_flow(HttpRequest("PUT", URI), responses=[(403, DENIAL), (503, {}), (200, {})])
    assert response.status_code == 200
    assert len(calls) == 3
    assert len(contexts) == 1
    assert all(call[3][HEADER] == TOKEN for call in calls[1:])


def test_token_replay_does_not_follow_redirect(run_flow):
    calls, contexts, response = run_flow(
        HttpRequest("PUT", URI),
        responses=[
            (403, DENIAL),
            (307, {}, {"Location": "https://untrusted.example/target"}),
        ],
    )
    assert response.status_code == 307
    assert len(calls) == 2
    assert len(contexts) == 1


def test_cross_origin_challenge_does_not_acquire(run_flow):
    target = "https://untrusted.example/subscriptions/" + SUBSCRIPTION + "/resourceGroups/probe"
    calls, contexts, response = run_flow(
        HttpRequest("PUT", URI), responses=[(307, {}, {"Location": target}), (403, DENIAL)]
    )
    assert response.status_code == 403
    assert len(calls) == 2
    assert contexts == []


def test_token_is_not_debug_logged(run_flow, caplog):
    caplog.set_level("DEBUG")
    _, _, response = run_flow(
        HttpRequest("PUT", URI),
        extra_policies=[
            NetworkTraceLoggingPolicy(logging_enable=True),
            HttpLoggingPolicy(),
        ],
    )
    assert response.status_code == 200
    assert TOKEN not in caplog.text


def test_token_is_not_debug_logged_on_retry(run_flow, caplog):
    caplog.set_level("DEBUG")
    calls, contexts, response = run_flow(
        HttpRequest("PUT", URI),
        responses=[(403, DENIAL), (503, {}), (200, {})],
        extra_policies=[NetworkTraceLoggingPolicy(logging_enable=True), HttpLoggingPolicy()],
    )
    assert response.status_code == 200
    assert len(calls) == 3
    assert len(contexts) == 1
    assert TOKEN not in caplog.text


def test_authentication_policies_run_on_replay(run_flow):
    class AuthenticationProbe(SansIOHTTPPolicy):
        def __init__(self):
            self.count = 0

        def on_request(self, request):
            self.count += 1
            request.http_request.headers["Authorization"] = "test-auth"

    authentication = AuthenticationProbe()
    calls, _, response = run_flow(HttpRequest("PUT", URI), extra_policies=[authentication])
    assert response.status_code == 200
    assert authentication.count == 2
    assert all(call[3]["Authorization"] == "test-auth" for call in calls)


def test_context_is_immutable_and_envelope_escapes_uri():
    context = PolicyTokenRequestContext(URI + '&name="quoted"', "PUT", SUBSCRIPTION, b'{ "number":1.00 }')
    envelope = context.get_request_body()
    assert json.loads(envelope)["operation"]["uri"] == context.uri
    assert b'{ "number":1.00 }' in envelope
    with pytest.raises(AttributeError):
        context.content = b"{}"


@pytest.fixture(params=["sync", "async"])
def default_provider(request):
    def bind(acquire, subscription_id=SUBSCRIPTION):
        if request.param == "sync":
            provider = create_policy_token_provider(acquire, subscription_id=subscription_id)
            return lambda context: provider(context)

        async def async_acquire(*args, **kwargs):
            await asyncio.sleep(0)
            return acquire(*args, **kwargs)

        provider = create_async_policy_token_provider(async_acquire, subscription_id=subscription_id)
        return lambda context: asyncio.run(provider(context))

    return bind


@pytest.mark.parametrize("body", [None, b"", b'{\r\n "number":1.00, "escaped":"\\u0061"\r\n}'])
def test_default_provider_preserves_body_and_safe_options(default_provider, body):
    result = acquisition_result()
    captured = []

    def acquire(parameters, **kwargs):
        captured.append((parameters, parameters.read(), kwargs))
        return result

    context = PolicyTokenRequestContext(URI, "PATCH", SUBSCRIPTION, body)
    provider = default_provider(acquire)
    assert provider(context) is result
    assert captured[0][1] == context.get_request_body()
    assert captured[0][2] == {"logging_enable": False, "permit_redirects": False}
    assert captured[0][0].closed


def test_default_provider_accepts_case_insensitive_subscription(default_provider):
    subscription = "abcdef01-2345-6789-abcd-ef0123456789"
    acquire = Mock(return_value=acquisition_result())
    provider = default_provider(acquire, subscription_id=subscription.upper())
    context = PolicyTokenRequestContext(URI, "DELETE", subscription.upper(), None)
    assert provider(context)["token"] == TOKEN
    acquire.assert_called_once()


def test_default_provider_rejects_subscription_mismatch(default_provider):
    acquire = Mock()
    provider = default_provider(acquire, subscription_id="11111111-1111-1111-1111-111111111111")
    context = PolicyTokenRequestContext(URI, "PUT", SUBSCRIPTION, b"{}")
    with pytest.raises(ValueError, match="different subscription"):
        provider(context)
    acquire.assert_not_called()


def test_default_provider_preserves_acquisition_error(default_provider):
    failure = ServiceRequestError("offline acquisition error")
    captured = []

    def acquire(parameters, **kwargs):
        captured.append(parameters)
        raise failure

    provider = default_provider(acquire)
    with pytest.raises(ServiceRequestError) as error:
        provider(PolicyTokenRequestContext(URI, "PUT", SUBSCRIPTION, b"{}"))
    assert error.value is failure
    assert captured[0].closed


@pytest.mark.parametrize("factory", [create_policy_token_provider, create_async_policy_token_provider])
def test_default_provider_rejects_invalid_configuration(factory):
    with pytest.raises(ValueError):
        factory(Mock(), subscription_id="not-a-subscription")
    with pytest.raises(TypeError, match="must be callable"):
        factory(None, subscription_id=SUBSCRIPTION)


def test_async_default_provider_preserves_cancellation():
    captured = []

    async def acquire(parameters, **kwargs):
        captured.append(parameters)
        raise asyncio.CancelledError()

    provider = create_async_policy_token_provider(acquire, subscription_id=SUBSCRIPTION)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(provider(PolicyTokenRequestContext(URI, "PUT", SUBSCRIPTION, b"{}")))
    assert captured[0].closed


@pytest.mark.parametrize("retry_acquisition", [False, True])
@pytest.mark.parametrize("builtin", [False, True])
def test_generated_policy_client_provider_and_opt_in(retry_acquisition, builtin, caplog):
    # Exercise the README adapter when the adjacent policy package is available.
    policy_module = pytest.importorskip("azure.mgmt.resource.policy")
    storage_module = pytest.importorskip("azure.mgmt.storage")
    caplog.set_level("DEBUG")
    session = Mock(spec=requests.Session)
    calls = []

    def wire_request(method, url, **kwargs):
        data = kwargs["data"]
        if hasattr(data, "read"):
            data = data.read()
        if isinstance(data, str):
            data = data.encode("utf-8")
        headers = dict(kwargs["headers"])
        calls.append((method, url, data, headers, kwargs))
        if method == "GET":
            status, payload = 200, {"name": "probestorage", "tags": {"existing": "preserved"}}
        elif "/acquirePolicyToken?" in url:
            assert kwargs["allow_redirects"] is False
            acquisition_count = sum("/acquirePolicyToken?" in call[1] for call in calls)
            status, payload = (503, {}) if retry_acquisition and acquisition_count == 1 else (200, acquisition_result())
        elif HEADER in headers:
            status, payload = 200, {"name": "probestorage", "tags": json.loads(data)["tags"]}
        else:
            status, payload = 403, DENIAL
        response = requests.Response()
        response.status_code = status
        response.headers["Content-Type"] = "application/json"
        response._content = json.dumps(payload).encode("utf-8")
        response._content_consumed = True
        response.raw = SimpleNamespace(enforce_content_length=False)
        response.reason = "Test"
        return response

    session.request.side_effect = wire_request
    credential = Mock(spec=TokenCredential)
    credential.get_token.return_value = AccessToken("offline-test", 4102444800)
    token_client = (
        None
        if builtin
        else policy_module.PolicyClient(
            credential,
            SUBSCRIPTION,
            api_version="2025-11-01",
            transport=RequestsTransport(session=session, session_owner=False),
            logging_enable=True,
            retry_backoff_factor=0,
        )
    )

    provider = (
        None
        if builtin
        else create_policy_token_provider(token_client.policy_tokens.acquire, subscription_id=SUBSCRIPTION)
    )

    guarded_client = storage_module.StorageManagementClient(
        credential,
        SUBSCRIPTION,
        transport=RequestsTransport(session=session, session_owner=False),
        per_call_policies=[] if builtin else [ExternalEvaluationPolicy(provider)],
        logging_enable=True,
    )
    try:
        account = guarded_client.storage_accounts.get_properties("probe-rg", "probestorage")
        tags = {**(account.tags or {}), "external-evaluation-example": "enabled"}
        updated_account = guarded_client.storage_accounts.update("probe-rg", "probestorage", {"tags": tags})
        assert updated_account.name == "probestorage"
        assert updated_account.tags == {"existing": "preserved", "external-evaluation-example": "enabled"}
        assert len(calls) == (5 if retry_acquisition else 4)
        assert calls[0][0] == "GET"
        assert calls[1][0] == calls[-1][0] == "PATCH"
        assert all(
            "/providers/Microsoft.Storage/storageAccounts/probestorage" in call[1] for call in (calls[1], calls[-1])
        )
        body = calls[1][2]
        assert calls[-1][2] == body
        assert all(b',"content":' + body in call[2] for call in calls[2:-1])
        assert calls[-1][3][HEADER] == TOKEN
        assert all(call[3]["Authorization"] == "Bearer offline-test" for call in calls)
        if builtin:
            assert calls[2][1] == (
                "https://management.azure.com/subscriptions/"
                + SUBSCRIPTION
                + "/resourceGroups/probe-rg/providers/Microsoft.Authorization/acquirePolicyToken?api-version=2026-07-01"
            )
        assert TOKEN not in caplog.text
    finally:
        guarded_client.close()
        if token_client is not None:
            token_client.close()


@pytest.mark.parametrize("builtin", [False, True])
def test_generated_async_user_example(builtin, caplog):
    policy_module = pytest.importorskip("azure.mgmt.resource.policy.aio")
    storage_module = pytest.importorskip("azure.mgmt.storage.aio")
    caplog.set_level("DEBUG")
    calls = []

    class GeneratedAsyncTransport(MemoryAsyncTransport):
        async def send(self, request, **kwargs):
            body = request.content
            if hasattr(body, "read"):
                body = body.read()
            if isinstance(body, str):
                body = body.encode("utf-8")
            headers = dict(request.headers)
            calls.append((request.method, request.url, body, headers))
            if request.method == "GET":
                status, payload = 200, {"name": "probestorage", "tags": {"existing": "preserved"}}
            elif "/acquirePolicyToken?" in request.url:
                status, payload = 200, acquisition_result()
            elif HEADER in headers:
                status, payload = 200, {"name": "probestorage", "tags": json.loads(body)["tags"]}
            else:
                status, payload = 403, DENIAL
            response = AsyncMock(spec=RestAsyncHttpResponse)
            response.status_code = status
            response.request = request
            response.headers = {"Content-Type": "application/json"}
            response.reason = "Test"
            response.content_type = "application/json"
            response.content = json.dumps(payload).encode("utf-8")
            response.text.return_value = json.dumps(payload)
            response.json.return_value = payload
            response.read.return_value = response.content
            return response

    async def example():
        credential = AsyncMock(spec=AsyncTokenCredential)
        credential.get_token.return_value = AccessToken("offline-test", 4102444800)
        async with AsyncExitStack() as stack:
            provider = None
            if not builtin:
                token_client = await stack.enter_async_context(
                    policy_module.PolicyClient(
                        credential,
                        SUBSCRIPTION,
                        api_version="2025-11-01",
                        transport=GeneratedAsyncTransport([]),
                        logging_enable=True,
                    )
                )
                provider = create_async_policy_token_provider(
                    token_client.policy_tokens.acquire, subscription_id=SUBSCRIPTION
                )
            storage_client = await stack.enter_async_context(
                storage_module.StorageManagementClient(
                    credential,
                    SUBSCRIPTION,
                    transport=GeneratedAsyncTransport([]),
                    per_call_policies=[] if builtin else [AsyncExternalEvaluationPolicy(provider)],
                    logging_enable=True,
                )
            )
            account = await storage_client.storage_accounts.get_properties("probe-rg", "probestorage")
            tags = {**(account.tags or {}), "external-evaluation-example": "enabled"}
            updated_account = await storage_client.storage_accounts.update("probe-rg", "probestorage", {"tags": tags})
            assert updated_account.name == "probestorage"
            assert updated_account.tags == {"existing": "preserved", "external-evaluation-example": "enabled"}

    asyncio.run(example())
    assert len(calls) == 4
    assert [call[0] for call in calls] == ["GET", "PATCH", "POST", "PATCH"]
    assert "/providers/Microsoft.Storage/storageAccounts/probestorage" in calls[1][1]
    assert calls[1][2] == calls[3][2]
    assert b',"content":' + calls[1][2] in calls[2][2]
    assert calls[3][3][HEADER] == TOKEN
    assert TOKEN not in caplog.text


@pytest.fixture(params=["sync", "async"])
def builtin_flow(request):
    def run(http_request, responses=None, *, disabled=None, api_version="2026-07-01", logging=False):
        events = []

        class Probe(SansIOHTTPPolicy):
            def __init__(self, name):
                self.name = name

            def on_request(self, pipeline_request):
                events.append((self.name, pipeline_request.http_request.url, id(pipeline_request.context)))
                pipeline_request.http_request.headers["x-test-" + self.name] = "configured"

        responses = responses or [(403, DENIAL), (200, {"token": TOKEN}), (200, {})]
        common = {
            "external_evaluation_api_version": api_version,
            "per_call_policies": [Probe("upstream")],
        }
        if disabled is not None:
            common["disable_external_evaluation"] = disabled
        if request.param == "sync":
            transport = MemoryTransport(responses)
            policies = [
                RedirectPolicy(),
                RetryPolicy(retry_backoff_factor=0),
                Probe("downstream"),
                NetworkTraceLoggingPolicy(logging_enable=logging),
                HttpLoggingPolicy(),
            ]
            with ARMPipelineClient(
                "https://management.azure.com", policies=policies, transport=transport, **common
            ) as client:
                try:
                    response = client._pipeline.run(http_request).http_response
                except HttpResponseError as error:
                    response = error
            return transport.calls, events, response

        async def run_async():
            transport = MemoryAsyncTransport(responses)
            policies = [
                AsyncRedirectPolicy(),
                AsyncRetryPolicy(retry_backoff_factor=0),
                Probe("downstream"),
                NetworkTraceLoggingPolicy(logging_enable=logging),
                HttpLoggingPolicy(),
            ]
            async with AsyncARMPipelineClient(
                "https://management.azure.com", policies=policies, transport=transport, **common
            ) as client:
                try:
                    response = (await client._pipeline.run(http_request)).http_response
                except HttpResponseError as error:
                    response = error
            return transport.calls, events, response

        return asyncio.run(run_async())

    return run


@pytest.mark.parametrize("method", ["PUT", "PATCH", "POST", "DELETE"])
@pytest.mark.parametrize("request_type", [LegacyHttpRequest, HttpRequest])
def test_builtin_acquisition_preserves_exact_operation(builtin_flow, method, request_type):
    body = b'{\r\n "value":1.00, "escape":"\\u0061", "ordered":null\r\n}'
    kwargs = {"data" if request_type is LegacyHttpRequest else "content": body}
    request = request_type(method, URI, headers={"Content-Type": "application/json", "If-Match": '"etag"'}, **kwargs)
    calls, events, response = builtin_flow(request)
    assert response.status_code == 200
    assert [call[0] for call in calls] == [method, "POST", method]
    assert calls[0][2] == calls[2][2] == body
    assert b',"content":' + body in calls[1][2]
    assert calls[2][3]["If-Match"] == '"etag"'
    assert calls[2][3][HEADER] == TOKEN
    assert HEADER not in calls[1][3]
    assert "If-Match" not in calls[1][3]
    assert all(call[3]["x-test-downstream"] == "configured" for call in calls)
    downstream_contexts = [event[2] for event in events if event[0] == "downstream"]
    assert downstream_contexts[0] == downstream_contexts[2] != downstream_contexts[1]
    assert "api-version=2026-07-01" in calls[1][1]


@pytest.mark.parametrize(
    "path,expected_scope",
    [
        ("/subscriptions/" + SUBSCRIPTION + "/providers/Microsoft.Compute/widgets/a", "/subscriptions/" + SUBSCRIPTION),
        (
            "/subscriptions/" + SUBSCRIPTION + "/resourceGroups/Group%20One/providers/Microsoft.Storage/widgets/a",
            "/subscriptions/" + SUBSCRIPTION + "/resourceGroups/Group%20One",
        ),
        (
            "/providers/Microsoft.Management/managementGroups/GroupOne/providers/Microsoft.Authorization/policyAssignments/a",
            "/providers/Microsoft.Management/managementGroups/GroupOne",
        ),
    ],
)
def test_builtin_scope_and_cloud_routing(builtin_flow, path, expected_scope):
    host = "https://management.usgovcloudapi.net"
    calls, _, response = builtin_flow(HttpRequest("DELETE", host + path + "?api-version=operation-version"))
    assert response.status_code == 200
    assert (
        calls[1][1]
        == host + expected_scope + "/providers/Microsoft.Authorization/acquirePolicyToken?api-version=2026-07-01"
    )
    assert "content" not in json.loads(calls[1][2])["operation"]


@pytest.mark.parametrize("blocking_hint", [None, {}, {"shouldDeny": False}, {"shouldDeny": "true"}])
def test_every_policy_violation_must_be_actionable(builtin_flow, blocking_hint):
    denial = copy.deepcopy(DENIAL)
    evaluation = {} if blocking_hint is None else {"missingPolicyTokenDetails": blocking_hint}
    denial["error"]["details"] = [
        {
            "code": "RequestDisallowedByPolicy",
            "additionalInfo": [{"type": "PolicyViolation", "info": {"evaluationDetails": evaluation}}],
        }
    ]
    calls, _, response = builtin_flow(HttpRequest("PUT", URI), responses=[(403, denial)])
    assert response.status_code == 403
    assert len(calls) == 1


@pytest.mark.parametrize(
    "status,payload",
    [
        (200, {"result": "Succeeded", "results": [{"policyAction": "Deny", "reason": "test denial"}]}),
        (200, b"not-json"),
        (403, {"error": {"code": "AuthorizationFailed"}}),
        (200, {"token": "bad\r\nheader"}),
    ],
)
def test_builtin_acquisition_failure_preserves_both_responses(builtin_flow, status, payload):
    calls, _, error = builtin_flow(HttpRequest("DELETE", URI), responses=[(403, DENIAL), (status, payload)])
    assert len(calls) == 2
    assert isinstance(error, HttpResponseError)
    assert error.status_code == 403
    assert error.error.code == "RequestDisallowedByPolicy"
    assert isinstance(error.__cause__, PolicyTokenAcquisitionError)
    assert error.__cause__.response.status_code == status
    assert error.__cause__.response.body()
    assert TOKEN not in str(error)


def test_builtin_acquisition_and_replay_reuse_retry_without_logging_tokens(builtin_flow, caplog):
    caplog.set_level("DEBUG")
    calls, _, response = builtin_flow(
        HttpRequest("PUT", URI),
        responses=[(403, DENIAL), (503, {}), (200, {"token": TOKEN}), (503, {}), (200, {})],
        logging=True,
    )
    assert response.status_code == 200
    assert [call[0] for call in calls] == ["PUT", "POST", "POST", "PUT", "PUT"]
    assert "/providers/Microsoft.Authorization/acquirePolicyToken" in caplog.text
    assert TOKEN not in caplog.text


def test_builtin_reentry_runs_upstream_acquisition_policies(builtin_flow):
    calls, events, response = builtin_flow(HttpRequest("DELETE", URI))
    assert response.status_code == 200
    assert sum(event[0] == "upstream" for event in events) == 2
    assert calls[1][3]["x-test-upstream"] == "configured"
    assert "_external_evaluation_acquire" not in calls[1][4]


def test_builtin_second_denial_does_not_reacquire(builtin_flow):
    calls, _, response = builtin_flow(
        HttpRequest("PUT", URI), responses=[(403, DENIAL), (200, {"token": TOKEN}), (403, DENIAL)]
    )
    assert response.status_code == 403
    assert len(calls) == 3


def test_builtin_acquisition_redirect_does_not_forward_operation(builtin_flow):
    calls, _, error = builtin_flow(
        HttpRequest("PUT", URI),
        responses=[(403, DENIAL), (307, {}, {"Location": "https://untrusted.example/acquire"})],
    )
    assert isinstance(error, HttpResponseError)
    assert len(calls) == 2
    assert error.__cause__.response.status_code == 307


def test_builtin_is_default_enabled_with_opt_out(builtin_flow):
    calls, _, response = builtin_flow(HttpRequest("DELETE", URI), responses=[(403, DENIAL)], disabled=True)
    assert response.status_code == 403
    assert len(calls) == 1


@pytest.mark.parametrize("client_type", [ARMPipelineClient, AsyncARMPipelineClient])
def test_builtin_handles_opaque_pipeline_and_explicit_policy(client_type):
    opaque = object()
    client = client_type("https://management.azure.com", policies=[], pipeline=opaque)
    assert client._pipeline is opaque

    with pytest.raises(ValueError, match="opaque pipeline"):
        client_type("https://management.azure.com", pipeline=opaque, disable_external_evaluation=False)

    explicit_policy = (
        AsyncExternalEvaluationPolicy() if client_type is AsyncARMPipelineClient else ExternalEvaluationPolicy()
    )
    with pytest.raises(ValueError, match="explicit external-evaluation policy"):
        client_type("https://management.azure.com", policies=[explicit_policy], disable_external_evaluation=False)

    client_with_explicit = client_type("https://management.azure.com", policies=[explicit_policy])
    assert client_with_explicit._pipeline._impl_policies == [explicit_policy]
    if client_type is AsyncARMPipelineClient:
        asyncio.run(client_with_explicit.close())
    else:
        client_with_explicit.close()

    with pytest.raises(TypeError, match="must be a bool"):
        client_type("https://management.azure.com", disable_external_evaluation="true")


def test_valid_token_is_authoritative(run_flow):
    calls, contexts, response = run_flow(HttpRequest("DELETE", URI), result={"token": TOKEN})
    assert response.status_code == 200
    assert len(calls) == 2
    assert len(contexts) == 1


def test_builtin_api_version_override(builtin_flow):
    calls, _, response = builtin_flow(HttpRequest("DELETE", URI), api_version="2026-06-01")
    assert response.status_code == 200
    assert calls[1][1].endswith("?api-version=2026-06-01")
    assert calls[0][1] == calls[2][1] == URI


def test_provider_http_error_preserves_original_denial(run_flow):
    failure = HttpResponseError(
        response=MemoryResponse(HttpRequest("POST", URI), 401, {"error": {"code": "Unauthorized"}})
    )
    calls, _, error = run_flow(HttpRequest("DELETE", URI), provider_error=failure)
    assert error.status_code == 403
    assert error.__cause__ is failure
    assert len(calls) == 1


def test_concurrent_async_builtin_requests_do_not_share_tokens():
    async def exercise():
        arrivals = 0
        barrier = asyncio.Event()
        calls = []

        class ConcurrentTransport(MemoryAsyncTransport):
            async def send(self, request, **kwargs):
                nonlocal arrivals
                body = request.content
                calls.append((request.method, request.url, body, dict(request.headers)))
                if "/acquirePolicyToken?" in request.url:
                    operation = json.loads(body)["operation"]
                    value = operation["content"]["value"]
                    return MemoryAsyncResponse(request, 200, {"token": "PoP token-" + str(value)})
                value = json.loads(body)["value"]
                if HEADER not in request.headers:
                    arrivals += 1
                    if arrivals == 2:
                        barrier.set()
                    await barrier.wait()
                    return MemoryAsyncResponse(request, 403, DENIAL)
                assert request.headers[HEADER] == "PoP token-" + str(value)
                return MemoryAsyncResponse(request, 200, {"value": value})

        async with AsyncARMPipelineClient(
            "https://management.azure.com",
            policies=[AsyncRetryPolicy()],
            transport=ConcurrentTransport([]),
            disable_external_evaluation=False,
        ) as client:
            requests_to_send = [
                HttpRequest(
                    "PATCH",
                    URI,
                    headers={"Content-Type": "application/json"},
                    content=json.dumps({"value": value}).encode("utf-8"),
                )
                for value in (1, 2)
            ]
            results = await asyncio.wait_for(
                asyncio.gather(*(client._pipeline.run(request) for request in requests_to_send)), timeout=5
            )
            assert [json.loads(result.http_response.text())["value"] for result in results] == [1, 2]
        assert len(calls) == 6

    asyncio.run(exercise())


@pytest.mark.parametrize("asynchronous", [False, True])
def test_reentry_preserves_http_policy_chain_and_closes_transport_once(asynchronous):
    events = []
    closed = []
    responses = [(403, DENIAL), (200, {"token": TOKEN}), (200, {})] * 2

    class Stage(HTTPPolicy):
        def send(self, request):
            events.append(request.http_request.url)
            return self.next.send(request)

    class AsyncStage(AsyncHTTPPolicy):
        async def send(self, request):
            events.append(request.http_request.url)
            return await self.next.send(request)

    class Transport(MemoryTransport):
        def close(self):
            closed.append(True)

    class AsyncTransport(MemoryAsyncTransport):
        async def close(self):
            closed.append(True)

    if not asynchronous:
        transport = Transport(responses)
        with ARMPipelineClient(
            "https://management.azure.com",
            policies=[RetryPolicy()],
            per_call_policies=[Stage()],
            transport=transport,
        ) as client:
            for _ in range(2):
                assert client._pipeline.run(HttpRequest("DELETE", URI)).http_response.status_code == 200
        calls = transport.calls
    else:

        async def exercise():
            transport = AsyncTransport(responses)
            async with AsyncARMPipelineClient(
                "https://management.azure.com",
                policies=[AsyncRetryPolicy()],
                per_call_policies=[AsyncStage()],
                transport=transport,
            ) as client:
                for _ in range(2):
                    assert (await client._pipeline.run(HttpRequest("DELETE", URI))).http_response.status_code == 200
            return transport.calls

        calls = asyncio.run(exercise())
    assert len(calls) == 6
    assert len(events) == 4
    assert sum("/acquirePolicyToken?" in event for event in events) == 2
    assert all("_external_evaluation_acquire" not in call[4] for call in calls)
    assert len(closed) == 1


@pytest.mark.parametrize("copy_behavior", ["raises", "same_instance"])
@pytest.mark.parametrize("client_type", [ARMPipelineClient, AsyncARMPipelineClient])
def test_reentry_supports_non_copyable_custom_policies(copy_behavior, client_type):
    seen = []

    class CustomPolicy(SansIOHTTPPolicy):
        def __copy__(self):
            if copy_behavior == "raises":
                raise TypeError("Cannot copy this policy")
            return self

        def on_request(self, request):
            seen.append(request.http_request.url)

    responses = [(403, DENIAL), (200, {"token": TOKEN}), (200, {})]
    policy = CustomPolicy()
    if client_type is ARMPipelineClient:
        transport = MemoryTransport(responses)
        with client_type(
            "https://management.azure.com",
            policies=[RetryPolicy()],
            per_call_policies=[policy],
            transport=transport,
        ) as client:
            assert client._pipeline.run(HttpRequest("DELETE", URI)).http_response.status_code == 200
    else:

        async def exercise():
            transport = MemoryAsyncTransport(responses)
            async with client_type(
                "https://management.azure.com",
                policies=[AsyncRetryPolicy()],
                per_call_policies=[policy],
                transport=transport,
            ) as client:
                assert (await client._pipeline.run(HttpRequest("DELETE", URI))).http_response.status_code == 200

        asyncio.run(exercise())
    assert len(seen) == 2
    assert "/acquirePolicyToken?" in seen[1]


@pytest.mark.parametrize("client_type", [ARMPipelineClient, AsyncARMPipelineClient])
def test_reentry_binding_does_not_create_reference_cycle(client_type):
    transport = MemoryAsyncTransport([]) if client_type is AsyncARMPipelineClient else MemoryTransport([])
    client = client_type("https://management.azure.com", policies=[], transport=transport)
    pipeline_ref = weakref.ref(client._pipeline)
    if client_type is AsyncARMPipelineClient:
        asyncio.run(client.close())
    else:
        client.close()
    del client
    gc.collect()
    assert pipeline_ref() is None
