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

import base64
import copy
import time
import json
import re
import binascii
from typing import Any, Mapping, Optional, Sequence, Union, Tuple

from urllib.parse import quote as urllib_quote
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

# Cosmos resource ID validation regex breakdown:
# ^ Match start of string.
# [^/\#?] Match any character that is not /\#?\n\r\t.
# $ End of string
_VALID_COSMOS_RESOURCE = re.compile(r"^[^/\\#?\t\r\n]*$")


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


def GetResourceIdOrFullNameFromLink(resource_link: str) -> str:
    """Gets resource id or full name from resource link.

    :param str resource_link:
    :return: The resource id or full name from the resource link.
    :rtype: str
    """
    # For named based, the resource link is the full name
    if IsNameBased(resource_link):
        return TrimBeginningAndEndingSlashes(resource_link)

    # Padding the resource link with leading and trailing slashes if not already
    if resource_link[-1] != "/":
        resource_link = resource_link + "/"

    if resource_link[0] != "/":
        resource_link = "/" + resource_link

    # The path will be in the form of
    # /[resourceType]/[resourceId]/ .... /[resourceType]/[resourceId]/ or
    # /[resourceType]/[resourceId]/ .... /[resourceType]/
    # The result of split will be in the form of
    # ["", [resourceType], [resourceId] ... ,[resourceType], [resourceId], ""]
    # In the first case, to extract the resourceId it will the element
    # before last ( at length -2 ) and the the type will before it
    # ( at length -3 )
    # In the second case, to extract the resource type it will the element
    # before last ( at length -2 )
    path_parts = resource_link.split("/")
    if len(path_parts) % 2 == 0:
        # request in form
        # /[resourceType]/[resourceId]/ .... /[resourceType]/[resourceId]/.
        return str(path_parts[-2])
    raise ValueError("Failed Parsing ResourceID from link: {0}".format(resource_link))


def GetPathFromLink(resource_link: str, resource_type: str = "") -> str:
    """Gets path from resource link with optional resource type

    :param str resource_link:
    :param str resource_type:
    :return: Path from resource link with resource type appended (if provided).
    :rtype: str
    """
    resource_link = TrimBeginningAndEndingSlashes(resource_link)

    if IsNameBased(resource_link):
        # Replace special characters in string using the %xx escape. For example,
        # space(' ') would be replaced by %20 This function is intended for quoting
        # the path section of the URL and excludes '/' to be quoted as that's the
        # default safe char
        resource_link = urllib_quote(resource_link)

    # Padding leading and trailing slashes to the path returned both for name based and resource id based links
    if resource_type:
        return "/" + resource_link + "/" + resource_type + "/"
    return "/" + resource_link + "/"


def IsNameBased(link: Optional[str]) -> bool:
    """Finds whether the link is name based or not

    :param str link:

    :return:
        True if link is name-based; otherwise, False.
    :rtype: boolean
    """
    if not link:
        return False

    # trimming the leading "/"
    if link.startswith("/") and len(link) > 1:
        link = link[1:]

    # Splitting the link(separated by "/") into parts
    parts = link.split("/")

    # First part should be "dbs"
    if not (parts and parts[0].lower() == "dbs"):
        return False

    # The second part is the database id(ResourceID or Name) and cannot be empty
    if len(parts) < 2 or not parts[1]:
        return False

    # Either ResourceID or database name
    databaseID = parts[1]

    # Length of databaseID(in case of ResourceID) is always 8
    if len(databaseID) != 8:
        return True

    return not IsValidBase64String(str(databaseID))


def IndexOfNth(s: str, value: str, n: int) -> int:
    """Gets the index of Nth occurrence of a given character in a string.

    :param str s: Input string
    :param str value: Input char to be searched.
    :param int n: Nth occurrence of char to be searched.
    :return: Index of the Nth occurrence in the string.
    :rtype: int
    """
    remaining = n
    for i, elt in enumerate(s):
        if elt == value:
            remaining -= 1
            if remaining == 0:
                return i
    return -1


def IsValidBase64String(string_to_validate: str) -> bool:
    """Verifies if a string is a valid Base64 encoded string, after
    replacing '-' with '/'

    :param string string_to_validate: String to validate.
    :return: Whether given string is a valid base64 string or not.
    :rtype: str
    """
    # '-' is not supported char for decoding in Python(same as C# and Java) which has
    # similar logic while parsing ResourceID generated by backend
    try:
        buffer = base64.standard_b64decode(string_to_validate.replace("-", "/"))
        if len(buffer) != 4:
            return False
    except Exception as e:  # pylint: disable=broad-except
        if isinstance(e, binascii.Error):
            return False
        raise e
    return True


def TrimBeginningAndEndingSlashes(path: str) -> str:
    """Trims beginning and ending slashes

    :param str path:

    :return:
        Path with beginning and ending slashes trimmed.
    :rtype: str
    """
    if path.startswith("/"):
        # Returns substring starting from index 1 to end of the string
        path = path[1:]

    if path.endswith("/"):
        # Returns substring starting from beginning to last but one char in the string
        path = path[:-1]

    return path


# Parses the paths into a list of token each representing a property
def ParsePaths(paths: list[str]) -> list[str]:
    segmentSeparator = "/"
    tokens = []
    for path in paths:
        currentIndex = 0

        while currentIndex < len(path):
            if path[currentIndex] != segmentSeparator:
                raise ValueError(f"Invalid path character at index {currentIndex}")

            currentIndex += 1
            if currentIndex == len(path):
                break

            # " and ' are treated specially in the sense that they can have the / (segment separator)
            # between them which is considered part of the token
            if path[currentIndex] == '"' or path[currentIndex] == "'":
                quote = path[currentIndex]
                newIndex = currentIndex + 1

                while True:
                    newIndex = path.find(quote, newIndex)
                    if newIndex == -1:
                        raise ValueError(f"Invalid path character at index {currentIndex}")

                    # check if the quote itself is escaped by a preceding \ in which case it's part of the token
                    if path[newIndex - 1] != "\\":
                        break
                    newIndex += 1

                # This will extract the token excluding the quote chars
                token = path[currentIndex + 1: newIndex]
                tokens.append(token)
                currentIndex = newIndex + 1
            else:
                newIndex = path.find(segmentSeparator, currentIndex)
                token = None
                if newIndex == -1:
                    # This will extract the token from currentIndex to end of the string
                    token = path[currentIndex:]
                    currentIndex = len(path)
                else:
                    # This will extract the token from currentIndex to the char before the segmentSeparator
                    token = path[currentIndex:newIndex]
                    currentIndex = newIndex

                token = token.strip()
                tokens.append(token)

    return tokens


def create_scope_from_url(url: str) -> str:
    parsed_url = urlsplit(url)
    if not parsed_url.scheme or not parsed_url.hostname:
        raise ValueError(f"Invalid URL scheme or hostname: {parsed_url!r}")
    return parsed_url.scheme + "://" + parsed_url.hostname + "/.default"


def validate_cache_staleness_value(max_integrated_cache_staleness: Any) -> None:
    int(max_integrated_cache_staleness)  # Will throw error if data type cant be converted to int
    if max_integrated_cache_staleness < 0:
        raise ValueError("Parameter 'max_integrated_cache_staleness_in_ms' can only be an "
                         "integer greater than or equal to zero")


def _validate_resource(resource: Mapping[str, Any]) -> None:
    id_: Optional[str] = resource.get("id")
    if id_:
        try:
            if _VALID_COSMOS_RESOURCE.match(id_) is None:
                raise ValueError("Id contains illegal chars.")
            if id_[-1] in [" ", "\n"]:
                raise ValueError("Id ends with a space or newline.")
        except TypeError as e:
            raise TypeError("Id type must be a string.") from e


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
            manual = offer.offer_throughput
            maximum = offer.auto_scale_max_throughput
            increment = offer.auto_scale_increment_percent
            if manual is not None and maximum is not None:
                raise ValueError("Specify manual throughput or autoscale, not both.")
            for name, value in (
                ("auto_scale_max_throughput", maximum),
                ("auto_scale_increment_percent", increment),
            ):
                # Only builtin integers are accepted; bool and int subclasses are intentionally excluded.
                if value is not None and type(value) is not int:  # pylint: disable=unidiomatic-typecheck
                    raise TypeError(f"{name} must be an integer, not a boolean or another type.")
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
    upsert, read and delete take one argument; replace and patch take two.
    Each entry reads its own copy of the options, so entries can share a dictionary.
    Only upsert, replace, patch and delete entries accept ``if_match_etag``; the
    service backend ignores other conditions inside a batch, so they are rejected.
    Only patch operations accept ``filter_predicate``.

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
        elif name == "patch" and len(args) == 2:
            operation = {"operationType": "Patch", "id": args[0], "resourceBody": {"operations": args[1]}}
            filter_predicate = kwargs.pop("filter_predicate", None)
            if filter_predicate is not None:
                operation["resourceBody"]["condition"] = filter_predicate
        else:
            raise ValueError(f"Invalid operation name or argument count at batch index {index}.")

        if name in ("create", "upsert", "replace"):
            if not isinstance(operation["resourceBody"], Mapping):
                raise TypeError(f"{name} body at batch index {index} must be a mapping.")
            operation["resourceBody"] = dict(operation["resourceBody"])

        # The service backend ignores these conditions inside a batch, so an entry
        # the app meant to protect would run unchecked.
        if "if_none_match_etag" in kwargs:
            raise TypeError(
                f"if_none_match_etag is not supported at batch index {index}: the service does not check it "
                "inside a batch. Remove it."
            )
        if name in ("create", "read") and "if_match_etag" in kwargs:
            raise TypeError(
                f"if_match_etag is not supported on {name} at batch index {index}: the service does not check it "
                "there. Use it only on upsert, replace, patch or delete entries."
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
