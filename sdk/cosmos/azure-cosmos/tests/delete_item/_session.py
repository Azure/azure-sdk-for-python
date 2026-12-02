# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import contextmanager
from unittest.mock import patch


@contextmanager
def capture_requests(transport, description):
    requests = []
    with patch.object(transport, "send", wraps=transport.send) as send:
        yield requests
    requests.extend(call.args[0] for call in send.call_args_list)
    assert requests, description
