# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------

import pytest
from azure.monitor.cloudhealth.aio import DataPlaneClient
from azure.monitor.cloudhealth.models import IngestHealthReportResult

pytestmark = pytest.mark.asyncio


async def test_ingest_health_report(
    async_credential, health_report_body, repeatability_headers, make_transport, assert_ingestion_request
):
    transport, response = make_transport(async_mode=True)
    responses = []
    async with DataPlaneClient(
        "https://example.cloudhealth.azure.com", async_credential, transport=transport
    ) as client:
        result = await client.health_report_ingestion.ingest_health_report(
            "frontend-web-app",
            health_report_body,
            headers=repeatability_headers,
            raw_response_hook=responses.append,
        )

    assert isinstance(result, IngestHealthReportResult)
    assert result.accepted is True
    assert responses[0].http_response is response
    assert responses[0].http_response.headers["Repeatability-Result"] == "accepted"
    transport.send.assert_awaited_once()
    assert_ingestion_request(transport.send.call_args.args[0], body=health_report_body, headers=repeatability_headers)


@pytest.mark.parametrize(
    "options,expected_version",
    [
        ({}, "2026-10-01-preview"),
        ({"api_version": None}, "2026-10-01-preview"),
        ({"api_version": "2027-01-01-preview"}, "2027-01-01-preview"),
        ({"api_version": ""}, ""),
    ],
    ids=["omitted", "none", "override", "empty"],
)
async def test_ingest_health_report_api_version(
    async_credential, health_report_payload, make_transport, assert_ingestion_request, options, expected_version
):
    transport, _ = make_transport(async_mode=True)
    async with DataPlaneClient(
        "https://example.cloudhealth.azure.com", async_credential, transport=transport, **options
    ) as client:
        result = await client.health_report_ingestion.ingest_health_report("frontend-web-app", health_report_payload)

    assert result.accepted is True
    transport.send.assert_awaited_once()
    assert_ingestion_request(transport.send.call_args.args[0], api_version=expected_version)


async def test_ingest_health_report_error(async_credential, health_report_payload, make_transport, service_error):
    status_code, code, error_type, model_type = service_error
    transport, response = make_transport(
        async_mode=True,
        status_code=status_code,
        payload={"error": {"code": code, "message": "The health report was rejected."}},
    )
    async with DataPlaneClient(
        "https://example.cloudhealth.azure.com", async_credential, transport=transport, retry_total=0
    ) as client:
        with pytest.raises(error_type) as error:
            await client.health_report_ingestion.ingest_health_report("frontend-web-app", health_report_payload)

    assert error.value.status_code == status_code
    assert error.value.response is response
    assert error.value.error.code == code
    assert error.value.error.message == "The health report was rejected."
    if model_type is not None:
        assert isinstance(error.value.model, model_type)
    transport.send.assert_awaited_once()
