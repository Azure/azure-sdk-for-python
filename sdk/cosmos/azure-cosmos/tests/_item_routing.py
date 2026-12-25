# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import pytest


def needs_python_transport(*case):
    return pytest.param(*case, marks=pytest.mark.skip(
        reason="Queries and read-all do not accept a custom transport, so this test cannot make one region fail."
    ))
