# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Paged backends for container listing tests."""

from azure.core.utils import CaseInsensitiveDict
from azure.cosmos._backend.contracts import BackendPage
from azure.cosmos._backend.cosmos_backend import CosmosBackend
from azure.cosmos.aio._backend.cosmos_backend import AsyncCosmosBackend


class _FakePagedBackend(CosmosBackend):
    """Fake that keeps the request it receives and returns one page of results."""

    def __init__(self, body: bytes) -> None:
        """Store the page body to return."""
        self.body = body
        self.prepared = None

    def execute_pages(self, prepared, *, deadline=None):
        """Keep the request and return one page with the stored body."""
        self.prepared = prepared
        yield BackendPage(
            status_code=200,
            continuation=None,
            headers=CaseInsensitiveDict({"x-ms-request-charge": "2.0"}),
            body=self.body,
        )

    def execute(self, prepared, *, deadline=None):
        """Fail the test. Listing must ask for pages, not a single reply."""
        raise AssertionError("listing must ask for pages, not a single reply")


class _AsyncFakePagedBackend(AsyncCosmosBackend):
    """Async version of ``_FakePagedBackend``."""

    def __init__(self, body: bytes) -> None:
        """Store the page body to return."""
        self.body = body
        self.prepared = None

    async def execute_pages(self, prepared, *, deadline=None):
        """Keep the request and return one page with the stored body."""
        self.prepared = prepared
        yield BackendPage(
            status_code=200,
            continuation=None,
            headers=CaseInsensitiveDict({"x-ms-request-charge": "2.0"}),
            body=self.body,
        )

    async def execute(self, prepared, *, deadline=None):
        """Fail the test. Listing must ask for pages, not a single reply."""
        raise AssertionError("listing must ask for pages, not a single reply")
