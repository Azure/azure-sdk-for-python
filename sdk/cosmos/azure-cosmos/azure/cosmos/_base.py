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

"""Base functions in the Azure Cosmos database service.
"""

import copy
import time
import json
import re
from typing import Any, Mapping, Optional, Sequence, Union, Tuple

from urllib.parse import urlsplit
from azure.core import MatchConditions

from ._constants import _Constants as Constants
from ._cosmos_responses import CosmosDict
from .offer import ThroughputProperties


# pylint: disable=protected-access
#cspell:ignore PPAF, ppaf

_COMMON_OPTIONS = {
    'initial_headers': 'initialHeaders',
    'access_condition': 'accessCondition',
    'session_token': 'sessionToken',
    'offer_enable_ru_per_minute_throughput': 'offerEnableRUPerMinuteThroughput',
    'disable_ru_per_minute_usage': 'disableRUPerMinuteUsage',
    'continuation': 'continuation',
    'content_type': 'contentType',
    'is_query_plan_request': 'isQueryPlanRequest',
    'supported_query_features': 'supportedQueryFeatures',
    'query_version': 'queryVersion',
    'priority': 'priorityLevel',
    'no_response': 'responsePayloadOnWriteDisabled',
    'retry_write': Constants.Kwargs.RETRY_WRITE,
    'max_item_count': 'maxItemCount',
    'throughput_bucket': 'throughputBucket',
    'excluded_locations': Constants.Kwargs.EXCLUDED_LOCATIONS,
    "availability_strategy": Constants.Kwargs.AVAILABILITY_STRATEGY
}

# Characters an ID can't contain: /, \, #, ?, tab, carriage return and newline.
_INVALID_ID_CHARACTER = re.compile(r"[/\\#?\t\r\n]")


def _get_match_headers(kwargs: dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    if_match = kwargs.pop('if_match', None)
    if_none_match = kwargs.pop('if_none_match', None)
    match_condition = kwargs.pop('match_condition', None)
    if match_condition == MatchConditions.IfNotModified:
        if_match = kwargs.pop('etag', None)
        if not if_match:
            raise ValueError("'match_condition' specified without 'etag'.")
    elif match_condition == MatchConditions.IfPresent:
        if_match = '*'
    elif match_condition == MatchConditions.IfModified:
        if_none_match = kwargs.pop('etag', None)
        if not if_none_match:
            raise ValueError("'match_condition' specified without 'etag'.")
    elif match_condition == MatchConditions.IfMissing:
        if_none_match = '*'
    elif match_condition is None:
        etag = kwargs.pop('etag', None)
        if etag is not None:
            raise ValueError("'etag' specified without 'match_condition'.")
    else:
        raise TypeError("Invalid match condition: {}".format(match_condition))
    return if_match, if_none_match


def build_options(kwargs: dict[str, Any]) -> dict[str, Any]:
    options = kwargs.pop('request_options', kwargs.pop('feed_options', {}))
    for key, value in _COMMON_OPTIONS.items():
        if key in kwargs:
            options[value] = kwargs.pop(key)
    if Constants.Kwargs.READ_TIMEOUT in kwargs:
        options[Constants.Kwargs.READ_TIMEOUT] = kwargs[Constants.Kwargs.READ_TIMEOUT]
    if Constants.Kwargs.TIMEOUT in kwargs:
        options[Constants.Kwargs.TIMEOUT] = kwargs[Constants.Kwargs.TIMEOUT]


    options[Constants.OperationStartTime] = time.time()
    if_match, if_none_match = _get_match_headers(kwargs)
    if if_match:
        options['accessCondition'] = {'type': 'IfMatch', 'condition': if_match}
    if if_none_match:
        options['accessCondition'] = {'type': 'IfNoneMatch', 'condition': if_none_match}
    return options


def create_scope_from_url(url: str) -> str:
    parsed_url = urlsplit(url)
    if not parsed_url.scheme or not parsed_url.hostname:
        raise ValueError(f"Invalid URL scheme or hostname: {parsed_url!r}")
    return parsed_url.scheme + "://" + parsed_url.hostname + "/.default"


def validate_cache_staleness_value(max_integrated_cache_staleness: Any) -> None:
    message = "max_integrated_cache_staleness_in_ms must be a non-negative integer or None."
    if type(max_integrated_cache_staleness) is not int:  # pylint: disable=unidiomatic-typecheck
        raise TypeError(message)
    if max_integrated_cache_staleness < 0:
        raise ValueError(message)


def _validate_resource(resource: Mapping[str, Any], *, resource_type: Optional[str] = None) -> None:
    id_: Optional[str] = resource.get("id")
    if id_:
        try:
            invalid = _INVALID_ID_CHARACTER.search(id_)
            if invalid and resource_type:
                raise ValueError(f"The {resource_type} ID is not valid because it contains {invalid.group()!r}.")
            if invalid and not (invalid.group() == "\n" and invalid.end() == len(id_)):
                raise ValueError("Id contains illegal chars.")
            if id_[-1] in [" ", "\n"]:
                if resource_type:
                    raise ValueError(f"The {resource_type} ID is not valid because it ends with a space.")
                raise ValueError("Id ends with a space or newline.")
        except TypeError as e:
            raise TypeError("Id type must be a string.") from e


def _validate_throughput_fields(offer: ThroughputProperties) -> None:
    for name, value in (
        ("offer_throughput", offer.offer_throughput),
        ("auto_scale_max_throughput", offer.auto_scale_max_throughput),
        ("auto_scale_increment_percent", offer.auto_scale_increment_percent),
    ):
        # Only builtin integers are accepted; bool and int subclasses are intentionally excluded.
        if value is not None and type(value) is not int:  # pylint: disable=unidiomatic-typecheck
            raise TypeError(f"{name} must be an integer, not a boolean or another type.")


def _set_throughput_options(
    offer: Optional[Union[int, ThroughputProperties]], request_options: dict[str, Any],
) -> None:
    """Replace provisioning options with explicitly supplied throughput.

    :param dict[str, Any] request_options: Working creation options updated in place.
    :param int or azure.cosmos.ThroughputProperties or None offer: Explicit throughput, or None to retain options.
    :return: None.
    :rtype: None
    """
    if offer is not None:
        request_options.pop("offerThroughput", None)
        request_options.pop("autoUpgradePolicy", None)
        if isinstance(offer, bool):
            raise TypeError("offer_throughput must be int or ThroughputProperties, not bool")
        if isinstance(offer, int):
            request_options["offerThroughput"] = offer
        elif isinstance(offer, ThroughputProperties):
            _validate_throughput_fields(offer)
            manual = offer.offer_throughput
            maximum = offer.auto_scale_max_throughput
            increment = offer.auto_scale_increment_percent
            if manual is not None and maximum is not None:
                raise ValueError("Specify manual throughput or autoscale, not both.")
            if maximum is not None:
                autoscale: dict[str, Any] = {"maxThroughput": maximum}
                if increment is not None:
                    autoscale["autoUpgradePolicy"] = {"throughputPolicy": {"incrementPercent": increment}}
                request_options["autoUpgradePolicy"] = json.dumps(autoscale)
            elif increment is not None:
                raise ValueError("auto_scale_max_throughput is required with auto_scale_increment_percent")
            elif manual is not None:
                request_options["offerThroughput"] = manual
            else:
                raise ValueError("ThroughputProperties must specify manual throughput or an autoscale maximum.")
        else:
            raise TypeError("offer_throughput must be int or ThroughputProperties")


def _deserialize_throughput(throughput: list[CosmosDict]) -> ThroughputProperties:
    properties = throughput[0]
    offer_autopilot: Optional[dict[str, Any]] = properties['content'].get('offerAutopilotSettings')
    if offer_autopilot and 'autoUpgradePolicy' in offer_autopilot:
        return ThroughputProperties(
            properties=properties,
            auto_scale_max_throughput=offer_autopilot['maxThroughput'],
            auto_scale_increment_percent=offer_autopilot['autoUpgradePolicy']['throughputPolicy']['incrementPercent']
        )
    if offer_autopilot:
        return ThroughputProperties(
            properties=properties,
            auto_scale_max_throughput=offer_autopilot['maxThroughput']
        )
    return ThroughputProperties(
        offer_throughput=properties["content"]["offerThroughput"],
        properties=properties
    )


def _replace_throughput(
    throughput: Union[int, ThroughputProperties],
    new_throughput_properties: dict[str, Any]
) -> None:
    """Write a new throughput into an existing offer before it is replaced.

    An int sets manual throughput. For ``ThroughputProperties``, the maximum
    autoscale throughput, the increment percent (0 included) and the manual
    throughput are written when set. The increment percent applies only when a
    maximum autoscale throughput is supplied.

    :param throughput: The new throughput.
    :type throughput: int or ~azure.cosmos.ThroughputProperties
    :param new_throughput_properties: The offer to update.
    :type new_throughput_properties: dict[str, Any]
    :raises TypeError: ``throughput`` is not an int or ``ThroughputProperties``.
    :raises ValueError: The replacement does not match the existing throughput mode.
    """
    content = new_throughput_properties["content"]
    autoscale = content.get("offerAutopilotSettings")
    if not isinstance(throughput, (int, ThroughputProperties)):
        raise TypeError("offer_throughput must be int or an instance of ThroughputProperties")
    manual = throughput if isinstance(throughput, int) else throughput.offer_throughput
    if manual is not None:
        if autoscale:
            raise ValueError("This resource uses autoscale throughput. Set auto_scale_max_throughput instead.")
        content["offerThroughput"] = manual
    elif isinstance(throughput, ThroughputProperties):
        maximum = throughput.auto_scale_max_throughput
        increment = throughput.auto_scale_increment_percent
        if not autoscale and (maximum is not None or increment is not None):
            raise ValueError("This resource uses manual throughput. Pass a manual RU/s value instead.")
        if maximum is not None:
            autoscale["maxThroughput"] = maximum
            if increment is not None:
                policy = autoscale.setdefault("autoUpgradePolicy", {}).setdefault("throughputPolicy", {})
                policy["incrementPercent"] = increment


def _format_batch_operations(
    operations: Sequence[Union[Tuple[str, Tuple[Any, ...]], Tuple[str, Tuple[Any, ...], dict[str, Any]]]]
) -> list[dict[str, Any]]:
    """Turn the caller's batch operations into the list the service expects.

    Each entry contains an operation name, its arguments and optional settings. Create,
    upsert, read and delete take one argument; replace takes two.
    Each entry reads its own copy of the options, so entries can share a dictionary.
    Only upsert, replace and delete entries accept ``if_match_etag``.
    No entry accepts ``if_none_match_etag``.

    :param operations: The batch operations.
    :type operations: Sequence[tuple]
    :return: One dict per operation.
    :rtype: list[dict[str, Any]]
    :raises ValueError: A batch entry is missing its type or argument tuple, contains more than three fields,
        names an unknown operation, has the wrong number of arguments, or has an empty ETag.
    :raises TypeError: An operation name is not a string, a create, upsert or replace body is not a
        mapping, a batch entry contains an option not supported
        by that operation (including ``if_none_match_etag`` on any entry and ``if_match_etag`` on create
        or read), or has an ETag that is not a string, including ``None``.
    """
    final_operations = []
    for index, batch_operation in enumerate(operations):
        if len(batch_operation) > 3:
            raise ValueError(f"Too many fields at batch index {index}. Use (name, args) or (name, args, options).")
        try:
            operation_type = batch_operation[0]
            args = batch_operation[1]
        except IndexError as e:
            raise ValueError(
                f"Operation {index} in batch is missing a field. Use (name, args) or (name, args, options)."
            ) from e
        entry_options = batch_operation[2] if len(batch_operation) == 3 else {}
        if not isinstance(entry_options, Mapping):
            raise TypeError(f"Options at batch index {index} must be a mapping.")
        kwargs = dict(entry_options)

        if not isinstance(operation_type, str):
            raise TypeError(f"Operation name at batch index {index} must be a string.")
        name = operation_type.lower()
        if name in ("create", "upsert") and len(args) == 1:
            operation = {"operationType": name.capitalize(), "resourceBody": args[0]}
        elif name in ("read", "delete") and len(args) == 1:
            operation = {"operationType": name.capitalize(), "id": args[0]}
        elif name == "replace" and len(args) == 2:
            operation = {"operationType": "Replace", "id": args[0], "resourceBody": args[1]}
        elif name == "patch":
            raise ValueError(f"Patch at batch index {index} is not supported in this preview.")
        else:
            raise ValueError(f"Invalid operation name or argument count at batch index {index}.")

        if name in ("create", "upsert", "replace"):
            if not isinstance(operation["resourceBody"], Mapping):
                raise TypeError(f"{name} body at batch index {index} must be a mapping.")
            operation["resourceBody"] = dict(operation["resourceBody"])

        if "if_none_match_etag" in kwargs:
            if_none_match_etag = kwargs["if_none_match_etag"]
            if name == "upsert" and isinstance(if_none_match_etag, str) and if_none_match_etag == "*":
                raise TypeError(
                    f'if_none_match_etag="*" is not supported on upsert at batch index {index}. '
                    "To write only if the item doesn't exist, use create. "
                    "If it already exists, the batch fails with a conflict (409)."
                )
            raise TypeError(f"if_none_match_etag is not supported on {name} at batch index {index}.")
        if name in ("create", "read") and "if_match_etag" in kwargs:
            raise TypeError(
                f"if_match_etag is not supported on {name} at batch index {index}. "
                "Use it only on upsert, replace or delete entries."
            )
        has_if_match_etag = "if_match_etag" in kwargs
        if_match_etag = kwargs.pop("if_match_etag", None)
        if kwargs:
            raise TypeError(f"Unsupported option {next(iter(kwargs))!r} for {name} at batch index {index}.")
        if has_if_match_etag and if_match_etag is None:
            raise TypeError(
                f"if_match_etag at batch index {index} is None. Pass the item's ETag, "
                "or remove if_match_etag to run the entry without a condition."
            )
        if if_match_etag is not None and not isinstance(if_match_etag, str):
            raise TypeError(
                f"if_match_etag at batch index {index} must be a string, not {type(if_match_etag).__name__}."
            )
        if if_match_etag is not None and not if_match_etag.strip():
            raise ValueError(f"if_match_etag at batch index {index} cannot be empty.")
        if if_match_etag is not None:
            operation["ifMatch"] = if_match_etag

        final_operations.append(operation)

    return final_operations


def _build_properties_cache(properties: dict[str, Any], container_link: str) -> dict[str, Any]:
    # Copy the partition key so a caller editing the returned properties cannot change the saved copy.
    return {
        "_self": properties.get("_self", None), "_rid": properties.get("_rid", None),
        "partitionKey": copy.deepcopy(properties.get("partitionKey", None)), "container_link": container_link
    }
