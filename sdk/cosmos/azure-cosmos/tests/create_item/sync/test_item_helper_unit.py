# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for the sync create helper. No request is sent.

The helper builds the request, passes it to the Rust backend, and turns the
response into a dict.
"""
from common.request_preparation import call_create_item_helper
from common.typed_requests import partition_key_header_text
import unittest
from unittest.mock import MagicMock

from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._helpers._item_operations import ItemHelper
from azure.cosmos._backend.errors import BindingProtocolError


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

def _capturing_backend(response):
    """A ``CosmosAdapter`` that records the request it gets and returns ``response``.

    It subclasses ``CosmosAdapter``, so the real ``run_operation`` runs.
    """
    class _CapturingSender(CosmosAdapter):
        name = "rust"

        def __init__(self) -> None:
            self.prepared = None

        def get_container_metadata(self, link):
            return ContainerMetadata("rid-cached")

        def execute(self, prepared, *, deadline=None):
            self.prepared = prepared
            return response

    return _CapturingSender()


class TestItemHelperConfiguredBackend(unittest.TestCase):
    """The Rust backend handles the call.

    The helper turns the backend's response into the dict the caller expects.
    """

    def test_backend_offered_a_well_formed_prepared_request_rust(self):
        """The helper builds a request and offers it to the backend. This
        checks the request carries the right operation, container, and body.
        """
        backend = _capturing_backend(BackendResponse(
            status_code=201,
            sub_status=0,
            headers=None,
            body=b'{"id":"x"}',
            diagnostics=None,
        ))

        call_create_item_helper(ItemHelper(backend),
            container_link="dbs/db/colls/c",
            body={"id": "x"},
        )

        prepared = backend.prepared
        self.assertIsNotNone(prepared)
        self.assertEqual(prepared.op, "create_item")
        self.assertEqual(prepared.container_link, "dbs/db/colls/c")
        self.assertEqual(prepared.body_bytes, b'{"id":"x"}')

    def test_real_backend_response_parsed_into_cosmos_dict_rust(self):
        """A successful backend response is returned to the caller as a dict."""
        backend = _capturing_backend(BackendResponse(
            status_code=201,
            sub_status=0,
            headers=None,
            body=b'{"id":"x","_etag":"\\"v1\\""}',
            diagnostics=None,
        ))

        result = call_create_item_helper(ItemHelper(backend),
            container_link="dbs/db/colls/c",
            body={"id": "x"},
        )

        self.assertIsNotNone(backend.prepared)
        # The result is a dict, so the caller reads fields by key.
        self.assertEqual(result["id"], "x")
        self.assertEqual(result["_etag"], '"v1"')


class TestItemHelperSkipsContainerLookup(unittest.TestCase):
    """The helper doesn't look up the container before sending."""

    def test_helper_does_not_look_up_container_rust(self):
        """The helper never calls ``get_container_metadata`` and sets no partition key;
        azure.cosmos._rust handles both."""
        backend = _capturing_backend(BackendResponse(201, 0, {}, b'{"id":"x"}'))
        backend.get_container_metadata = MagicMock(side_effect=BindingProtocolError("container lookup must not run"))
        result = call_create_item_helper(ItemHelper(backend),container_link="dbs/db/colls/c", body={"id": "x"})
        self.assertEqual(result["id"], "x")
        self.assertIsNone(partition_key_header_text(backend.prepared))
        backend.get_container_metadata.assert_not_called()


if __name__ == "__main__":
    unittest.main()
