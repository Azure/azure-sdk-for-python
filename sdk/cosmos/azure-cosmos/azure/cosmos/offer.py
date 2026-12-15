# The MIT License (MIT)
# Copyright (c) 2021 Microsoft Corporation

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

"""Create throughput properties in the Azure Cosmos DB SQL API service.
"""


from typing import Optional, Any, Mapping, TYPE_CHECKING

from .diagnostics import _DiagnosticsMixin

if TYPE_CHECKING:
    from ._cosmos_responses import CosmosDict


class ThroughputProperties(_DiagnosticsMixin):
    """Manual or autoscale throughput settings for a database or container.

    If ``replace_throughput()`` returns ``is_replace_pending=True``, the service has
    accepted the change but has not confirmed the new capacity. The capacity fields
    are ``None`` in that response. Use ``begin_replace_throughput()`` instead when
    you need to track the change until it finishes.

    If configuring auto-scale, `auto_scale_max_throughput` needs to be set and
    `auto_scale_increment_percent` can also be set in conjunction with it.
    The value of `offer_throughput` will not be allowed to be set in conjunction with the auto-scale settings.

    :keyword int offer_throughput: The provisioned throughput in request units per second as a number.
    :keyword int auto_scale_max_throughput: The max auto-scale throughput. It should have a valid throughput
     value between 1000 and 1000000 inclusive, in increments of 1000.
    :keyword int auto_scale_increment_percent: is the % from the base selected RU it increases at a given time,
     the increment percent should be greater than or equal to zero.
    :ivar bool is_replace_pending: Whether the service reported a pending throughput change.
    """

    def __init__(
        self,
        offer_throughput: Optional[int] = None,
        properties: Optional["CosmosDict"] = None,
        *,
        auto_scale_max_throughput: Optional[int] = None,
        auto_scale_increment_percent: Optional[int] = None,
    ) -> None:
        self.offer_throughput = offer_throughput
        self.properties = properties
        self.auto_scale_max_throughput = auto_scale_max_throughput
        self.auto_scale_increment_percent = auto_scale_increment_percent
        self.is_replace_pending = False

    def get_response_headers(self) -> Mapping[str, Any]:
        """Returns a copy of the response headers associated to this response

        :return: Dict of response headers
        :rtype: ~azure.core.utils.CaseInsensitiveDict
        """
        if self.properties is None:
            return {}
        try:
            return self.properties.get_response_headers()
        except AttributeError:
            return {}

Offer = ThroughputProperties
