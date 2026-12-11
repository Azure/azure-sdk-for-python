# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Errors for query features the SDK cannot execute."""
from azure.core.exceptions import ODataV4Format


_AGGREGATE_MESSAGE = "This aggregate query is not supported by this SDK for the requested query scope."


class UnsupportedQueryError(RuntimeError):
    """The driver cannot run a query feature in this scope."""

    @classmethod
    def from_driver(cls, error):
        message = str(error)
        prefix, marker, feature = message.partition("unsupported query feature: ")
        if marker and (feature == "aggregates" or feature.startswith("aggregates ")):
            message = f"{prefix}{_AGGREGATE_MESSAGE}\nDetails: {feature}"
        return cls(message)


class UnsupportedAggregateQueryFormat(ODataV4Format):
    """Explain unsupported aggregates without changing the service's response.

    :param dict value: The error body returned by the service.
    """

    def __init__(self, value):
        super().__init__(value)
        upgrade = ("Query contains 1 or more unsupported features. "
                   "Upgrade your SDK to a version that does support the requested features:")
        if isinstance(self.message, str) and self.message.startswith(upgrade) and any(
            f"Query contained {feature}, which the calling client does not support." in self.message
            for feature in ("Aggregate", "NonValueAggregate")
        ):
            self.message = self.message.replace(upgrade, _AGGREGATE_MESSAGE, 1)
