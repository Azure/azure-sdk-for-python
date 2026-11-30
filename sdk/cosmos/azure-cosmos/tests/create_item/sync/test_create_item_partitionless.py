# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
# Rust behavior test
"""The SDK doesn't support containers created without a partition key.

This test sends a create with that kind of key straight to the compiled part of
the SDK (azure.cosmos._rust), through ``BindingAdapter``, and checks that it is
refused.
"""
import json
import os
import uuid

import pytest

from azure.cosmos._backend.binding_adapter import BindingAdapter
from azure.cosmos._backend.contracts import PreparedRequest
from azure.cosmos._backend.operations import OP_CREATE_ITEM
from azure.cosmos._backend.partition_key_input import BindingPartitionKey

pytestmark = pytest.mark.cosmosEmulator


def test_partitionless_partition_key_is_rejected_rust():
    """The request is refused with ``ValueError`` or ``RuntimeError``, and the message contains "partitionless"."""

    # The client starts before the partition key is checked, so real account
    # settings (ACCOUNT_HOST, ACCOUNT_KEY) are needed.
    endpoint = os.environ.get("ACCOUNT_HOST")
    master_key = os.environ.get("ACCOUNT_KEY")
    if not endpoint or not master_key:
        pytest.skip(
            "ACCOUNT_HOST / ACCOUNT_KEY not set; the client starts before "
            "the partition key is checked, so real account settings are needed."
        )

    backend = BindingAdapter(endpoint=endpoint, master_key=master_key)
    body = {"id": uuid.uuid4().hex, "pk": "a"}
    prepared = PreparedRequest(
        op=OP_CREATE_ITEM,
        container_link="dbs/does_not_matter/colls/does_not_matter",
        body_bytes=json.dumps(body).encode("utf-8"),
        partition_key=BindingPartitionKey("empty_sentinel"),
        headers={},
    )

    # Accept either exception type, then check the message substring separately.
    try:
        with pytest.raises((ValueError, RuntimeError)) as excinfo:
            backend.execute(prepared)
    finally:
        backend.close()

    message = str(excinfo.value)
    assert "partitionless" in message.lower(), (
        "A partitionless partition key must be refused with a message that "
        "says 'partitionless'; got: {!r}".format(message)
    )
