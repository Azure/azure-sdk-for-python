# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""
Offline tests that the .beta.training_jobs pagers send the Foundry-Features opt-in header, any caller
headers, and the service's opaque continuation token on next-link requests.

The generic beta header tests check only the first request of each method. Here the HTTP session
behind the real transports is replaced, so each pager follows a two-page response without network
calls.
"""

import io
import json
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from urllib3.response import HTTPResponse
from azure.core.credentials import AccessToken
from azure.core.pipeline.transport import AioHttpTransport, RequestsTransport
from azure.ai.projects import AIProjectClient
from azure.ai.projects.aio import AIProjectClient as AsyncAIProjectClient


@pytest.mark.asyncio
@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("method", ["list", "list_artifacts"])
@pytest.mark.parametrize("custom_headers", [False, True])
async def test_training_jobs_preserve_paging_headers_and_opaque_token(is_async, method, custom_headers):
    endpoint = "https://example.test/api/projects/test-project"
    route = "/training_jobs" if method == "list" else "/training_jobs/training-job/artifacts"
    next_link = f"{endpoint}{route}?api-version=v1&$skipToken=a%2Bb%2Fc%3D%3D&maxpagesize=1"
    item = {"name": "training-job"} if method == "list" else {"path": "user_logs/std_log.txt", "contentLength": None}
    headers = (
        {
            "foundry-features": "Jobs=V1Preview,Other=V1Preview",
            "x-test-correlation": "offline-correlation",
        }
        if custom_headers
        else {}
    )
    original_headers = headers.copy()
    responses = []
    for payload in [{"value": [item], "nextLink": next_link}, {"value": [item]}]:
        content = json.dumps(payload).encode()
        if is_async:
            response = MagicMock(status=200, headers={"content-type": "application/json"}, reason="OK")
            response.read = AsyncMock(return_value=content)
        else:
            response = requests.Response()
            response.status_code = 200
            response.headers["content-type"] = "application/json"
            response.raw = HTTPResponse(body=io.BytesIO(content), preload_content=False)
            response._content = content
            response._content_consumed = True
        responses.append(response)

    session = MagicMock()
    credential = MagicMock(spec=["get_token"])
    token = AccessToken("offline-token", 4102444800)
    if is_async:
        session.request = AsyncMock(side_effect=responses)
        credential.get_token = AsyncMock(return_value=token)
        async with AsyncAIProjectClient(
            endpoint=endpoint,
            credential=credential,
            transport=AioHttpTransport(session=session, session_owner=False),
        ) as client:
            pager = (
                client.beta.training_jobs.list(headers=headers)
                if method == "list"
                else client.beta.training_jobs.list_artifacts("training-job", max_page_size=1, headers=headers)
            )
            items = [item async for item in pager]
    else:
        session.request.side_effect = responses
        credential.get_token.return_value = token
        with AIProjectClient(
            endpoint=endpoint,
            credential=credential,
            transport=RequestsTransport(session=session),
        ) as client:
            pager = (
                client.beta.training_jobs.list(headers=headers)
                if method == "list"
                else client.beta.training_jobs.list_artifacts("training-job", max_page_size=1, headers=headers)
            )
            items = list(pager)

    assert len(items) == 2
    calls = session.request.call_args_list
    assert len(calls) == 2
    for call in calls:
        sent_headers = {key.lower(): value for key, value in call.kwargs["headers"].items()}
        assert sent_headers["foundry-features"] == (
            original_headers["foundry-features"] if custom_headers else "Jobs=V1Preview"
        )
        if custom_headers:
            assert sent_headers["x-test-correlation"] == original_headers["x-test-correlation"]
    continuation_url = calls[-1].args[1] if len(calls[-1].args) > 1 else calls[-1].kwargs["url"]
    assert parse_qs(urlparse(continuation_url).query)["$skipToken"] == ["a+b/c=="]
    assert headers == original_headers or (not custom_headers and headers == {"Foundry-Features": "Jobs=V1Preview"})
