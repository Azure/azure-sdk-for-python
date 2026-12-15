# The MIT License (MIT)
# Copyright (c) 2014 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Diagnostic tools for Azure Cosmos database service operations.

``RecordDiagnostics`` has been removed. Read ``diagnostics`` on a result, Cosmos error or pager
independently of logging. Service headers remain available through ``get_response_headers()``.
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class CosmosDiagnostics:
    """A snapshot of one operation or page fetch, excluding customer data and driver log text."""

    operation: str
    duration_ms: float
    status_code: Optional[int]
    sub_status_code: Optional[int]
    activity_id: Optional[str]
    request_count: Optional[int]


class _DiagnosticsMixin:
    _diagnostics: Optional[CosmosDiagnostics] = None

    @property
    def diagnostics(self) -> Optional[CosmosDiagnostics]:
        """The operation summary, or None if this object was not returned by an operation."""
        return self._diagnostics


_RECORD_DIAGNOSTICS_REMOVED = (
    "RecordDiagnostics was removed in this version of the SDK, together with response_hook. "
    "Call get_response_headers() on an operation's result or pager to read the response headers, "
    "such as the request charge."
)


def __getattr__(name):
    if name == "RecordDiagnostics":
        raise AttributeError(_RECORD_DIAGNOSTICS_REMOVED)
    raise AttributeError(f"module 'azure.cosmos.diagnostics' has no attribute {name}")
