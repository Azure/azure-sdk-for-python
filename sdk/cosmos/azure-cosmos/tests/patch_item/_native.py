# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import contextmanager
from unittest.mock import patch

from azure.cosmos import _rust


@contextmanager
def assert_native_patch(*, asynchronous=False):
    name = "patch_item_async" if asynchronous else "patch_item"
    with patch.object(_rust, name, wraps=getattr(_rust, name)) as call:
        try:
            yield
        finally:
            call.assert_called_once()
