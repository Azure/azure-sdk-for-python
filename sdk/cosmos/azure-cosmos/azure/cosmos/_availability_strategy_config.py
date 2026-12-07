# The MIT License (MIT)
# Copyright (c) Microsoft Corporation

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

"""Configuration types for Azure Cosmos DB availability strategies."""

from typing import Optional, Any, Union

# Default values for cross-region hedging strategy
DEFAULT_THRESHOLD_MS = 500
DEFAULT_THRESHOLD_STEPS_MS = 100


class CrossRegionHedgingStrategy:
    """Settings for sending an additional request to another region.

    :param config: Set ``threshold_ms`` to the number of milliseconds to wait before
        sending the additional request. The default is 500. Client and request
        options do not support setting ``threshold_steps_ms``.
    :type config: dict[str, Any] or None
    :raises ValueError: A threshold is zero or negative.
    """
    def __init__(self, config: Optional[dict[str, Any]] = None) -> None:
        self._explicit_threshold_steps = config is not None and "threshold_steps_ms" in config
        if config is None:
            self.threshold_ms = DEFAULT_THRESHOLD_MS
            self.threshold_steps_ms = DEFAULT_THRESHOLD_STEPS_MS
        else:
            self.threshold_ms = config.get("threshold_ms", DEFAULT_THRESHOLD_MS)
            self.threshold_steps_ms = config.get("threshold_steps_ms", DEFAULT_THRESHOLD_STEPS_MS)

        if self.threshold_ms <= 0:
            raise ValueError("threshold_ms must be positive")
        if self.threshold_steps_ms <= 0:
            raise ValueError("threshold_steps_ms must be positive")


THRESHOLD_STEPS_ERROR = "threshold_steps_ms is not supported; availability_strategy accepts threshold_ms only."


def reject_threshold_steps(config: Any) -> None:
    """Raise TypeError if threshold_steps_ms was given.

    :param config: Availability strategy options or a previously constructed strategy.
    :type config: Any
    :raises TypeError: threshold_steps_ms was given.
    """
    if (
        isinstance(config, dict) and "threshold_steps_ms" in config
        # This module owns the strategy's explicit-option marker.
        or isinstance(config, CrossRegionHedgingStrategy) and config._explicit_threshold_steps  # pylint: disable=protected-access
    ):
        raise TypeError(THRESHOLD_STEPS_ERROR)


def _validate_request_hedging_strategy(
        config: Optional[Union[bool, dict[str, Any]]]
) -> Union[CrossRegionHedgingStrategy, bool, None]:
    """Interpret a single request's hedging setting.

    :param config: None inherits the client's setting. True enables hedging with the
        client's threshold or the 500 ms default. False disables hedging for this
        request. A dictionary supplies request-specific settings.
    :type config: dict[str, Any] or bool or None
    :returns: A strategy for a dictionary, or the original Boolean or None.
    :rtype: Union[CrossRegionHedgingStrategy, bool, None]
    """
    if isinstance(config, dict):
        # Validate dict values by attempting to create a strategy object
        return CrossRegionHedgingStrategy(config)
    # For bool and None, no validation needed as they are handled in the request object's `set_availability_strategy`
    return config


def validate_client_hedging_strategy(
        config: Union[bool, dict[str, Any]]
) -> Union[CrossRegionHedgingStrategy, None]:
    """Validate and create a CrossRegionHedgingStrategy for the client.

    :param config: Configuration for availability strategy. Can be:
        - True: Returns strategy with the default threshold_ms of 500
        - False: Returns False (default, explicitly disabled)
        - dict: Returns strategy with values from dict, using defaults for missing keys
    :type config: Union[bool, Dict[str, Any]]
    :returns: Validated configuration object, False if explicitly disabled, or None
    :rtype: Union[CrossRegionHedgingStrategy, None]
    """

    if isinstance(config, bool):
        if config:
            # True -> use default values
            return CrossRegionHedgingStrategy()
        # False -> nothing set by client, return None to allow request level override or default to no strategy
        return None

    # dict -> use values from dict
    return CrossRegionHedgingStrategy(config)
