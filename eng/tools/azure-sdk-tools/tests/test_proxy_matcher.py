# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import json
from unittest.mock import Mock

import pytest

from devtools_testutils import helpers, proxy_startup, sanitizers


@pytest.mark.parametrize(
    "record_mode,skip_recording",
    [(False, False), (True, False), (True, True)],
    ids=["playback", "record", "live"],
)
def test_common_matcher_ignores_api_version_only_in_playback(monkeypatch, record_mode, skip_recording):
    monkeypatch.setattr(helpers.is_live, "_cache", record_mode, raising=False)
    monkeypatch.setenv("AZURE_SKIP_LIVE_RECORDING", str(skip_recording))
    monkeypatch.setattr(sanitizers, "get_recording_id", lambda: None)
    http_client = Mock()
    monkeypatch.setattr(sanitizers, "get_http_client", lambda: http_client)

    proxy_startup.set_common_sanitizers()

    matcher_requests = [
        call.kwargs for call in http_client.request.call_args_list if call.kwargs["url"].endswith("/Admin/SetMatcher")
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
            "ignoredQueryParameters": "api-version",
        }

    if skip_recording:
        http_client.request.assert_not_called()
