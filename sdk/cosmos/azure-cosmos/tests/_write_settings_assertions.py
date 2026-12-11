# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import contextmanager
from unittest.mock import patch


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
