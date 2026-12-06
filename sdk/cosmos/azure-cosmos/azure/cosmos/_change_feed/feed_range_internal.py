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

"""Internal feed range types.

A feed range is a range of effective partition keys. An effective partition key is
the hex string made by hashing an item's partition key value.
"""
import base64
import json
from abc import ABC, abstractmethod
from typing import Any, Optional

from azure.cosmos._routing.routing_range import Range


class FeedRangeInternal(ABC):

    @abstractmethod
    def get_normalized_range(self) -> Range:
        pass

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        pass

    def _to_base64_encoded_string(self) -> str:
        data_json = json.dumps(self.to_dict())
        json_bytes = data_json.encode('utf-8')
        # Encode the bytes to a Base64 string
        base64_bytes = base64.b64encode(json_bytes)
        # Convert the Base64 bytes to a string
        return base64_bytes.decode('utf-8')


class FeedRangeInternalEpk(FeedRangeInternal):
    """A feed range defined by lower and upper effective partition key bounds.

    The SDK returns feed ranges to customers as the dictionary from ``to_dict``.
    ``from_json`` reads that dictionary back.
    """

    type_property_name = "Range"

    def __init__(self, feed_range: Range) -> None:
        if feed_range is None:
            raise ValueError("feed_range cannot be None")

        self._range = feed_range
        self._base64_encoded_string: Optional[str] = None

    def get_normalized_range(self) -> Range:
        return self._range.to_normalized_range()

    def to_dict(self) -> dict[str, Any]:
        return {
            self.type_property_name: self._range.to_dict()
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> 'FeedRangeInternalEpk':
        if data.get(cls.type_property_name):
            feed_range = Range.ParseFromDict(data.get(cls.type_property_name))
            return cls(feed_range)
        raise ValueError(f"Can not parse FeedRangeInternalEPK from the json,"
                         f" there is no property {cls.type_property_name}")

    def __str__(self) -> str:
        """Return the feed range as base64-encoded JSON text.

        The text is built on the first call and reused after that.

        :return: The base64-encoded JSON text of ``to_dict()``.
        """
        if self._base64_encoded_string is None:
            self._base64_encoded_string = self._to_base64_encoded_string()

        return self._base64_encoded_string
