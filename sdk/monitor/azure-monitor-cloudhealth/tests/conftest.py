# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------

import json
from datetime import timedelta
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from io import BytesIO
from unittest.mock import MagicMock, Mock
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
from azure.core.credentials import AccessToken, TokenCredential
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.exceptions import (
    ClientAuthenticationError,
    HttpResponseError,
    ResourceExistsError,
    ResourceNotFoundError,
)
from azure.core.pipeline.transport import AsyncHttpTransport, HttpTransport
from azure.core.rest import AsyncHttpResponse, HttpResponse
from azure.core.utils import case_insensitive_dict
from azure.monitor.cloudhealth.models import (
    EntityDiagnosticDefaultError,
    HealthReportEvaluationRule,
    HealthReportPayload,
    HealthState,
    PayloadTooLargeError,
    ServiceUnavailableError,
    SignalOperator,
    ThresholdRule,
    TooManyRequestsError,
    UnsupportedMediaTypeError,
)


@pytest.fixture
def credential():
    credential = Mock(spec=TokenCredential)
    credential.get_token.return_value = AccessToken("test-token", 4102444800)
    return credential


@pytest.fixture
def async_credential():
    credential = Mock(spec=AsyncTokenCredential)
    credential.get_token.return_value = AccessToken("test-token", 4102444800)
    return credential


@pytest.fixture
def health_report_payload():
    return {
        "signalName": "request-latency-p95",
        "displayName": "Request latency",
        "healthState": "Degraded",
        "value": 240,
        "evaluationRules": {
            "degradedRule": {"operator": "GreaterThan", "threshold": 200},
            "unhealthyRule": {"operator": "GreaterThanOrEqual", "threshold": 500},
        },
        "expiresInMinutes": 60,
        "additionalContext": "Latency exceeded the degraded threshold.",
    }


@pytest.fixture(params=["model", "dictionary", "bytes", "stream"])
def health_report_body(request, health_report_payload):
    if request.param == "model":
        return HealthReportPayload(
            signal_name="request-latency-p95",
            display_name="Request latency",
            health_state=HealthState.DEGRADED,
            value=240,
            evaluation_rules=HealthReportEvaluationRule(
                degraded_rule=ThresholdRule(operator=SignalOperator.GREATER_THAN, threshold=200),
                unhealthy_rule=ThresholdRule(operator=SignalOperator.GREATER_THAN_OR_EQUAL, threshold=500),
            ),
            expires_in_minutes=60,
            additional_context="Latency exceeded the degraded threshold.",
        )
    if request.param == "dictionary":
        return health_report_payload
    content = json.dumps(health_report_payload).encode("utf-8")
    if request.param == "bytes":
        return content
    stream = BytesIO(content)
    request.addfinalizer(stream.close)
    return stream


@pytest.fixture(params=["automatic", "provided"])
def repeatability_headers(request):
    if request.param == "provided":
        return {
            "repeatability-request-id": "a7a5a71a-7638-4ba7-9c64-762e0a331db2",
            "repeatability-first-sent": "Tue, 01 Dec 2026 20:00:00 GMT",
        }
    return None


@pytest.fixture
def make_transport():
    def create(*, async_mode=False, status_code=200, payload=None):
        response = Mock(spec=AsyncHttpResponse if async_mode else HttpResponse)
        response.status_code = status_code
        response.reason = HTTPStatus(status_code).phrase
        response.headers = case_insensitive_dict(
            {"Content-Type": "application/json", "Repeatability-Result": "accepted"}
        )
        response.content_type = "application/json"
        response.encoding = "utf-8"
        response.json.return_value = payload if payload is not None else {"accepted": True}
        response.text.return_value = json.dumps(response.json.return_value)
        response.content = response.text.return_value.encode("utf-8")
        response.read.return_value = response.content

        def send(request, **kwargs):
            response.request = request
            return response

        transport = MagicMock(spec=AsyncHttpTransport if async_mode else HttpTransport)
        transport.send.side_effect = send
        return transport, response

    return create


@pytest.fixture
def assert_ingestion_request(health_report_payload):
    def check(request, *, body=None, headers=None, api_version="2026-10-01-preview"):
        url = urlparse(request.url)
        assert request.method == "POST"
        assert url.scheme == "https"
        assert url.netloc == "example.cloudhealth.azure.com"
        assert url.path == "/api/entities/frontend-web-app/healthReports"
        assert parse_qs(url.query, keep_blank_values=True) == {"api-version": [api_version]}
        assert request.headers["Content-Type"] == "application/json"
        assert request.headers["Accept"] == "application/json"
        content = request.body
        if isinstance(body, BytesIO):
            assert content is body
            content = body.getvalue()
        assert json.loads(content) == health_report_payload
        request_id = request.headers["Repeatability-Request-ID"]
        first_sent = request.headers["Repeatability-First-Sent"]
        assert str(UUID(request_id)) == request_id
        assert parsedate_to_datetime(first_sent).utcoffset() == timedelta(0)
        if headers:
            assert request_id == headers["repeatability-request-id"]
            assert first_sent == headers["repeatability-first-sent"]

    return check


@pytest.fixture(
    params=[
        (400, "InvalidArgument", HttpResponseError, EntityDiagnosticDefaultError),
        (401, "Unauthorized", ClientAuthenticationError, None),
        (404, "NotFound", ResourceNotFoundError, None),
        (409, "Conflict", ResourceExistsError, None),
        (413, "PayloadTooLarge", HttpResponseError, PayloadTooLargeError),
        (415, "UnsupportedMediaType", HttpResponseError, UnsupportedMediaTypeError),
        (429, "TooManyRequests", HttpResponseError, TooManyRequestsError),
        (503, "ServiceUnavailable", HttpResponseError, ServiceUnavailableError),
    ],
    ids=["bad-request", "unauthorized", "not-found", "conflict", "too-large", "media-type", "throttled", "unavailable"],
)
def service_error(request):
    return request.param
