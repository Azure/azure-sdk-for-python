# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import contextmanager
from unittest.mock import patch

from azure.cosmos.http_constants import HttpHeaders


INVALID_TOKEN_RESPONSE = (
    201, 0,
    {HttpHeaders.SessionToken: "0:2", HttpHeaders.AlternateContentPath: "dbs/testDatabase/colls/testCollection"},
    b'{"id":"1","_self":"dbs/90U1AA==/colls/90U1AJ4o6iA=/docs/90U1AJ4o6iABCT0AAAAABA==/"}',
    None,
)


@contextmanager
def expect_write_settings(operation, **expected):
    """Record the settings of the prepared request and still send the write."""
    from azure.cosmos import _rust

    with patch.object(_rust, operation, wraps=getattr(_rust, operation)) as send:
        yield
    send.assert_called_once()
    settings = send.call_args.args[1].settings
    for name, value in expected.items():
        assert getattr(settings, name) == value
