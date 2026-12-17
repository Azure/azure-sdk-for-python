# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
# --------------------------------------------------------------------------
import pytest


@pytest.fixture(scope="session", autouse=True)
def add_sanitizers():
    """Offline transport tests do not use the service test proxy."""
