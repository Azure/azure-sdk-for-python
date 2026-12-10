# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Backend errors that propagate without retrying through another implementation."""
from __future__ import annotations

UNSUPPORTED_AGGREGATE_QUERY_MESSAGE = (
    "This aggregate query is not supported by this SDK for the requested query scope."
)


class PagePreflightError(RuntimeError):
    """The Rust extension is missing or the requested paging mode is not supported."""


class UnsupportedQueryError(RuntimeError):
    """The query uses a feature the SDK does not support."""


class BindingProtocolError(RuntimeError):
    """A prepared request or returned result violates the backend contract."""
