# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import json
from unittest.mock import Mock

import pytest

from devtools_testutils import helpers, ignore_api_version, proxy_startup, sanitizers


@pytest.fixture
def proxy_client(monkeypatch):
    monkeypatch.setattr(helpers.is_live, "_cache", False, raising=False)
    monkeypatch.setenv("AZURE_SKIP_LIVE_RECORDING", "false")
    monkeypatch.setattr(sanitizers, "get_recording_id", lambda: None)
    http_client = Mock()
    monkeypatch.setattr(sanitizers, "get_http_client", lambda: http_client)
    return http_client


@pytest.mark.parametrize(
    "record_mode,skip_recording",
    [(False, False), (True, False), (True, True)],
    ids=["playback", "record", "live"],
)
def test_common_matcher_keeps_api_version_check(monkeypatch, proxy_client, record_mode, skip_recording):
    monkeypatch.setattr(helpers.is_live, "_cache", record_mode, raising=False)
    monkeypatch.setenv("AZURE_SKIP_LIVE_RECORDING", str(skip_recording))

    proxy_startup.set_common_sanitizers()

    matcher_requests = [
        call.kwargs for call in proxy_client.request.call_args_list if call.kwargs["url"].endswith("/Admin/SetMatcher")
    ]
    if record_mode:
        assert matcher_requests == []
    else:
        assert len(matcher_requests) == 1
        matcher_request = matcher_requests[0]
        assert matcher_request["method"] == "POST"
        assert matcher_request["headers"] == {"x-abstraction-identifier": "CustomDefaultMatcher"}
        assert json.loads(matcher_request["body"]) == {
            "excludedHeaders": "Authorization, x-ms-client-request-id, x-ms-request-id, Accept-Encoding",
        }

    if skip_recording:
        proxy_client.request.assert_not_called()


@pytest.mark.parametrize(
    "record_mode,skip_recording",
    [(False, False), (True, False), (True, True)],
    ids=["playback", "record", "live"],
)
def test_ignore_api_version_only_in_playback(monkeypatch, proxy_client, record_mode, skip_recording):
    monkeypatch.setattr(helpers.is_live, "_cache", record_mode, raising=False)
    monkeypatch.setenv("AZURE_SKIP_LIVE_RECORDING", str(skip_recording))

    ignore_api_version()

    if record_mode:
        proxy_client.request.assert_not_called()
    else:
        proxy_client.request.assert_called_once()
        request = proxy_client.request.call_args.kwargs
        assert request["method"] == "POST"
        assert request["url"].endswith("/Admin/SetMatcher")
        assert request["headers"] == {"x-abstraction-identifier": "CustomDefaultMatcher"}
        assert json.loads(request["body"]) == {
            "excludedHeaders": "Authorization, x-ms-client-request-id, x-ms-request-id, Accept-Encoding",
            "ignoredQueryParameters": "api-version",
        }


def test_ignore_api_version_targets_active_recording(monkeypatch, proxy_client):
    monkeypatch.setattr(sanitizers, "get_recording_id", lambda: "active-recording")

    ignore_api_version()

    proxy_client.request.assert_called_once()
    assert proxy_client.request.call_args.kwargs["headers"] == {
        "x-abstraction-identifier": "CustomDefaultMatcher",
        "x-recording-id": "active-recording",
    }


def test_custom_matcher_can_restore_api_version_check(proxy_client):
    ignore_api_version()

    sanitizers.set_custom_default_matcher(
        excluded_headers=sanitizers.COMMON_MATCHER_EXCLUDED_HEADERS,
        ignored_query_parameters="",
    )

    assert proxy_client.request.call_count == 2
    assert json.loads(proxy_client.request.call_args.kwargs["body"]) == {
        "excludedHeaders": "Authorization, x-ms-client-request-id, x-ms-request-id, Accept-Encoding",
        "ignoredQueryParameters": "",
    }
