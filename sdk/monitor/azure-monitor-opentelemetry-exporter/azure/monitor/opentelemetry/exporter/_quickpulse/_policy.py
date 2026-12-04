# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import logging
import re
from typing import Any, Optional
from urllib.parse import SplitResult, urlsplit
from weakref import ReferenceType

from azure.core.pipeline import PipelineResponse, policies

from azure.monitor.opentelemetry.exporter._constants import (
    _ALLOWED_REDIRECT_DOMAIN_SUFFIXES,
)
from azure.monitor.opentelemetry.exporter._quickpulse._constants import (
    _QUICKPULSE_REDIRECT_HEADER_NAME,
)
from azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics import (
    LiveMetricsClient,
)

_logger = logging.getLogger(__name__)
_DNS_AUTHORITY = re.compile(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*(?::[0-9]+)?")


def _get_redirect_url(location: str) -> Optional[SplitResult]:
    """Return a redirect with a canonical trusted authority, or None if it is invalid.

    :param str location: The URL from the Live Metrics redirect header.
    """
    # Reject characters that URL parsers can strip or interpret as delimiters before parsing.
    if "\\" in location or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in location):
        return None
    try:
        parsed = urlsplit(location)
        port = parsed.port
    except ValueError:
        return None
    # Only a DNS name and an optional numeric port are valid in a QuickPulse authority.
    if parsed.scheme != "https" or not _DNS_AUTHORITY.fullmatch(parsed.netloc):
        return None
    host = parsed.hostname
    if host is None or not host.endswith(_ALLOWED_REDIRECT_DOMAIN_SUFFIXES):
        return None
    authority = host if port is None else f"{host}:{port}"
    return parsed._replace(netloc=authority)


# Quickpulse endpoint handles redirects via header instead of status codes
# We use a custom RedirectPolicy to handle this use case
# pylint: disable=protected-access
class _QuickpulseRedirectPolicy(policies.RedirectPolicy):
    def __init__(self, **kwargs: Any) -> None:
        # Weakref to LiveMetricsClient instance
        self._qp_client_ref: Optional[ReferenceType[LiveMetricsClient]] = None
        super().__init__(**kwargs)

    # Gets the redirect location from header
    def get_redirect_location(self, response: PipelineResponse) -> Optional[str]:
        redirect_location = response.http_response.headers.get(_QUICKPULSE_REDIRECT_HEADER_NAME)
        if not redirect_location:
            return None
        redirected_url = _get_redirect_url(redirect_location)
        if redirected_url is None:
            _logger.warning("QuickPulse redirect rejected: expected a trusted absolute HTTPS URL.")
            return None
        qp_client = self._qp_client_ref() if self._qp_client_ref else None
        if qp_client and qp_client._client:
            qp_client._client._base_url = f"{redirected_url.scheme}://{redirected_url.netloc}"
        return redirected_url.geturl()
