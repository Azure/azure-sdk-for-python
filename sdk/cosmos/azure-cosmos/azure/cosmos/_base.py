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

"""Shared helpers for resource links, request options, throughput settings and
transactional batch operations.
"""

import base64
import time
import json
import binascii
from typing import Any, Mapping, Optional, Sequence, Union, Tuple

from urllib.parse import quote as urllib_quote
from urllib.parse import urlsplit

from ._backend.capabilities import reject_removed_options
from ._constants import _Constants as Constants
from .offer import ThroughputProperties
# COMMON_OPTIONS lives in ``_helpers/_request_settings.py``, so ``build_options``
# and the item helpers use one keyword-to-option table. ``_COMMON_OPTIONS`` is
# the same table under its old name.
from ._helpers._request_settings import COMMON_OPTIONS as _COMMON_OPTIONS, get_match_headers
from ._helpers._resource_validation import validate_resource as _validate_resource

# pylint: disable=protected-access
#cspell:ignore PPAF, ppaf


def build_options(kwargs: dict[str, Any], *, copy_options: bool = False) -> dict[str, Any]:
    """Move the request options out of a method's keyword arguments.

    Update ``request_options`` (or ``feed_options``) in place unless a copy is requested.
    Move request options out of ``kwargs``, but leave ``timeout`` there as well.
    Record the operation start time and translate conditional request settings
    such as ``etag`` and ``match_condition`` into an access condition.

    :param kwargs: Keyword arguments of a public method. Options are removed from it.
    :type kwargs: dict[str, Any]
    :keyword bool copy_options: Copy the supplied options before adding per-call settings.
    :return: The request options.
    :rtype: dict[str, Any]
    :raises TypeError: An option was removed from the SDK, such as ``read_timeout``,
        or ``match_condition`` is not supported.
    :raises ValueError: ``etag`` was given without ``match_condition``, or a
        ``match_condition`` that needs an etag was given without one.
    """
    reject_removed_options(kwargs)
    options = kwargs.pop('request_options', kwargs.pop('feed_options', {}))
    if copy_options and isinstance(options, Mapping):
        options = dict(options)
    for key, value in _COMMON_OPTIONS.items():
        if key in kwargs:
            options[value] = kwargs.pop(key)
    if Constants.Kwargs.TIMEOUT in kwargs:
        options[Constants.Kwargs.TIMEOUT] = kwargs[Constants.Kwargs.TIMEOUT]

    options[Constants.OperationStartTime] = time.time()
    if_match, if_none_match = get_match_headers(kwargs)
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
def create_scope_from_url(url: str) -> str:
    """Return the Microsoft Entra token scope for an account URL.

    The scope is ``<scheme>://<host name>/.default``. Any port or path is dropped.

    :param str url: The account endpoint URL.
    :return: The token scope.
    :rtype: str
    :raises ValueError: The URL has no scheme or no host name.
    """
    parsed_url = urlsplit(url)
    if not parsed_url.scheme or not parsed_url.hostname:
        raise ValueError(f"Invalid URL scheme or hostname: {parsed_url!r}")
    return parsed_url.scheme + "://" + parsed_url.hostname + "/.default"


def validate_cache_staleness_value(max_integrated_cache_staleness: Any) -> None:
    """Check a ``max_integrated_cache_staleness_in_ms`` value.

    :param max_integrated_cache_staleness: Maximum age of a cached result in milliseconds.
    :type max_integrated_cache_staleness: Any
    :raises ValueError: The value is negative.
    :raises TypeError: The value is a bool or is not a number.
    """
    if isinstance(max_integrated_cache_staleness, bool) or not isinstance(
        max_integrated_cache_staleness, (int, float)
    ):
        raise TypeError("Parameter 'max_integrated_cache_staleness_in_ms' must be an integer.")
    if max_integrated_cache_staleness < 0:
        raise ValueError("Parameter 'max_integrated_cache_staleness_in_ms' can only be an "
                         "integer greater than or equal to zero")


def _stringify_auto_scale(offer: ThroughputProperties) -> str:
    """Return the autoscale settings of ``offer`` as a JSON string.

    :param offer: Throughput with ``auto_scale_max_throughput`` set.
    :type offer: ~azure.cosmos.ThroughputProperties
    :return: JSON with ``maxThroughput`` and, when set, the increment percent.
    :rtype: str
    """
    auto_scale_params: Optional[dict[str, Union[None, int, dict[str, Any]]]] = None
    max_throughput = offer.auto_scale_max_throughput
    increment_percent = offer.auto_scale_increment_percent
    auto_scale_params = {"maxThroughput": max_throughput}
    if increment_percent is not None:
        auto_scale_params["autoUpgradePolicy"] = {"throughputPolicy": {"incrementPercent": increment_percent}}
    auto_scale_settings = json.dumps(auto_scale_params)
    return auto_scale_settings


def _set_throughput_options(offer: Optional[Union[int, ThroughputProperties]], request_options: dict[str, Any]) -> None:
    """Add the throughput for a new database or container to the request options.

    An int is manual throughput. For ``ThroughputProperties``, autoscale settings
    and manual throughput are added when set. ``None`` adds nothing.

    :param offer: The throughput the caller passed.
    :type offer: int or ~azure.cosmos.ThroughputProperties or None
    :param request_options: The options to update.
    :type request_options: dict[str, Any]
    :raises ValueError: An increment percent was given without a maximum throughput.
    :raises TypeError: ``offer`` is not an int or ``ThroughputProperties``.
    """
    if isinstance(offer, int):
        request_options["offerThroughput"] = offer
    elif offer is not None:
        try:
            max_throughput = offer.auto_scale_max_throughput
            increment_percent = offer.auto_scale_increment_percent

            if max_throughput is not None:
                request_options['autoUpgradePolicy'] = _stringify_auto_scale(offer=offer)
            elif increment_percent:
                raise ValueError("auto_scale_max_throughput must be supplied in "
                                 "conjunction with auto_scale_increment_percent")
            if offer.offer_throughput:
                request_options["offerThroughput"] = offer.offer_throughput
        except AttributeError as e:
            raise TypeError("offer_throughput must be int or an instance of ThroughputProperties") from e


def _deserialize_throughput(throughput: list[dict[str, dict[str, Any]]]) -> ThroughputProperties:
    """Build ``ThroughputProperties`` from the first offer in a list.

    :param throughput: Offers returned by the service. Only the first is used.
    :type throughput: list[dict[str, dict[str, Any]]]
    :return: Autoscale or manual throughput, with the offer as ``properties``.
    :rtype: ~azure.cosmos.ThroughputProperties
    """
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

    Each operation is ``(type, args)`` or ``(type, args, options)``. Create,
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
        try:
            kwargs = batch_operation[2].copy()  # type: ignore[misc]
        except IndexError:
            kwargs = {}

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
        # An entry the app meant to protect must not run without its condition.
        # None often comes from item.get("_etag") on an item with no ETag.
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
    """Keep the container properties the SDK reuses: links, resource ID and partition key.

    :param properties: Container properties returned by the service.
    :type properties: dict[str, Any]
    :param str container_link: The container's name-based link.
    :return: ``_self``, ``_rid``, ``partitionKey`` and ``container_link``.
    :rtype: dict[str, Any]
    """
    return {
        "_self": properties.get("_self", None), "_rid": properties.get("_rid", None),
        "partitionKey": properties.get("partitionKey", None), "container_link": container_link
    }
