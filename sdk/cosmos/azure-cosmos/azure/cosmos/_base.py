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
from email.utils import formatdate
import json
import uuid
import binascii
from typing import Any, Dict, Mapping, Optional, Sequence, Union, Tuple, TYPE_CHECKING

from urllib.parse import quote as urllib_quote
from urllib.parse import unquote as urllib_unquote
from urllib.parse import urlsplit

from . import documents
from . import http_constants
from . import _runtime_constants
from ._query_aggregate_utils import (
    _AggregatePartialClassification,
    _classify_aggregate_partial,
    _get_select_value_aggregate_function,
)
from ._backend.capabilities import reject_removed_options
from ._constants import _Constants as Constants
from .auth import _get_authorization_header
from .offer import ThroughputProperties
from .partition_key import _Empty, _Undefined
# COMMON_OPTIONS lives in ``_helpers/_request_settings.py``, so ``build_options``
# and the item helpers use one keyword-to-option table. ``_COMMON_OPTIONS`` is
# the same table under its old name.
from ._helpers._request_settings import COMMON_OPTIONS as _COMMON_OPTIONS, get_match_headers
from ._helpers._paths import parse_paths
from ._helpers._resource_validation import validate_resource as _validate_resource

if TYPE_CHECKING:
    from ._cosmos_client_connection import CosmosClientConnection
    from .aio._cosmos_client_connection_async import CosmosClientConnection as AsyncClientConnection
    from ._global_partition_endpoint_manager_per_partition_automatic_failover import (
        _GlobalPartitionEndpointManagerForPerPartitionAutomaticFailover)
    from ._request_object import RequestObject
    from ._routing.routing_range import PartitionKeyRangeWrapper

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


def _merge_query_results(
        results: dict[str, Any],
        partial_result: dict[str, Any],
        query: Optional[Union[str, dict[str, Any]]]
) -> dict[str, Any]:
    """Merges partial query results from different partitions.

    This method is required for queries that are manually fanned out to multiple
    partitions or ranges within the SDK, such as prefix partition key queries.
    For non-aggregated queries, results from each partition are simply concatenated.
    However, for aggregate queries (COUNT, SUM, MIN, MAX, AVG), each partition
    returns a partial aggregate. This method merges these partial results to compute
    the final, correct aggregate value.

    TODO:This client-side aggregation is a temporary workaround. Ideally, this logic
    should be integrated into the core pipeline as aggregate queries are handled by DefaultExecutionContext,
    not MultiAggregatorExecutionContext, which is not split proof until the logic is moved to the core pipeline.
    This method handles the aggregation of results when a query spans multiple
    partitions. It specifically handles:
    1. Standard queries: Appends documents from partial_result to results.
    2. Aggregate queries that return a JSON object (e.g., `SELECT COUNT(1) FROM c`, `SELECT MIN(c.field) FROM c`).
    3. VALUE queries with aggregation that return a scalar value (e.g., `SELECT VALUE COUNT(1) FROM c`).

    :param dict[str, Any] results: The accumulated result's dictionary.
    :param dict[str, Any] partial_result: The new partial result dictionary to merge.
    :param query: The query being executed.
    :type query: str or dict[str, Any]
    :return: The merged result's dictionary.
    :rtype: dict[str, Any]
    """
    if not results:
        return partial_result

    partial_docs = partial_result.get("Documents")
    if not partial_docs:
        return results

    results_docs = results.get("Documents")

    partial_aggregate_class = _classify_aggregate_partial(partial_docs, query)
    results_aggregate_class = _classify_aggregate_partial(results_docs, query)

    if (
        partial_aggregate_class == _AggregatePartialClassification.OBJECT
        and results_aggregate_class == _AggregatePartialClassification.OBJECT
    ):
        agg_results = results_docs[0]["_aggregate"] # type: ignore[index]
        agg_partial = partial_docs[0]["_aggregate"]
        for key in agg_partial:
            if key not in agg_results:
                agg_results[key] = agg_partial[key]
            elif isinstance(agg_partial.get(key), dict) and "count" in agg_partial[key]:  # AVG
                if isinstance(agg_results.get(key), dict):
                    agg_results[key]["sum"] += agg_partial[key]["sum"]
                    agg_results[key]["count"] += agg_partial[key]["count"]
            elif key.lower().startswith("min"):
                agg_results[key] = min(agg_results[key], agg_partial[key])
            elif key.lower().startswith("max"):
                agg_results[key] = max(agg_results[key], agg_partial[key])
            else:  # COUNT, SUM
                agg_results[key] += agg_partial[key]
        return results

    if (
        partial_aggregate_class == _AggregatePartialClassification.VALUE
        and results_aggregate_class == _AggregatePartialClassification.VALUE
    ):
        aggregate_fn = _get_select_value_aggregate_function(query)
        if aggregate_fn is None:
            raise ValueError(
                "Invariant violation: VALUE aggregate classification requires a recognized aggregate function."
            )
        if aggregate_fn == "MIN":
            results_docs[0] = min(results_docs[0], partial_docs[0]) # type: ignore[index]
        elif aggregate_fn == "MAX":
            results_docs[0] = max(results_docs[0], partial_docs[0]) # type: ignore[index]
        elif aggregate_fn == "AVG":
            raise ValueError(
                "VALUE AVG aggregate merge across partitions is not supported client-side."
            )
        else:
            # COUNT/SUM are additive.
            results_docs[0] += partial_docs[0] # type: ignore[index]
        return results

    # Standard query, append documents
    if results_docs is None:
        results["Documents"] = partial_docs
    elif isinstance(results_docs, list) and isinstance(partial_docs, list):
        results_docs.extend(partial_docs)
    results["_count"] = len(results["Documents"])
    return results


def _raise_query_merge_value_error(merge_error: ValueError) -> None:
    """Raise a clearer user-facing error for unsupported VALUE aggregate merges.

    ``SELECT VALUE AVG(...)`` partials cannot be merged correctly client-side
    across multiple partition/range responses. We fail loudly instead of
    falling back to list concatenation (which would silently produce
    mathematically incorrect results).

    :param merge_error: ValueError raised while merging partial query results.
    :type merge_error: ValueError
    :raises ValueError: Always re-raises, potentially with a clearer message.
    """
    merge_message = str(merge_error)
    if "VALUE AVG aggregate merge across partitions is not supported client-side." in merge_message:
        raise ValueError(
            "Unsupported query shape for range-scoped pagination: "
            "SELECT VALUE AVG(...) cannot be merged client-side when the query "
            "scope spans multiple physical partitions."
        ) from merge_error
    raise merge_error

def GetHeaders(  # pylint: disable=too-many-statements,too-many-branches
        cosmos_client_connection: Union["CosmosClientConnection", "AsyncClientConnection"],
        default_headers: Mapping[str, Any],
        verb: str,
        path: str,
        resource_id: Optional[str],
        resource_type: str,
        operation_type: str,
        options: Mapping[str, Any],
        partition_key_range_id: Optional[str] = None,
        client_id: Optional[str] = None,
) -> dict[str, Any]:
    """Gets HTTP request headers.

    :param _cosmos_client_connection.CosmosClientConnection cosmos_client_connection:
    :param dict default_headers:
    :param str verb:
    :param str path:
    :param str resource_id:
    :param str resource_type:
    :param str operation_type:
    :param dict options:
    :param str partition_key_range_id:
    :param str client_id:
    :return: The HTTP request headers.
    :rtype: dict
    """
    headers = dict(default_headers)
    options = options or {}
    reject_removed_options(options)

    # SDK supported capabilities header for partition merge support
    headers[http_constants.HttpHeaders.SDKSupportedCapabilities] = \
        http_constants.SDKSupportedCapabilities.PARTITION_MERGE

    # Generate a new activity ID for each request client side.
    headers[http_constants.HttpHeaders.ActivityId] = GenerateGuidId()
    if cosmos_client_connection.UseMultipleWriteLocations:
        headers[http_constants.HttpHeaders.AllowTentativeWrites] = "true"

    pre_trigger_include = options.get("preTriggerInclude")
    if pre_trigger_include:
        headers[http_constants.HttpHeaders.PreTriggerInclude] = (
            pre_trigger_include if isinstance(pre_trigger_include, str) else (",").join(pre_trigger_include)
        )

    post_trigger_include = options.get("postTriggerInclude")
    if post_trigger_include:
        headers[http_constants.HttpHeaders.PostTriggerInclude] = (
            post_trigger_include if isinstance(post_trigger_include, str) else (",").join(post_trigger_include)
        )

    if options.get("maxItemCount"):
        headers[http_constants.HttpHeaders.PageSize] = options["maxItemCount"]

    access_condition = options.get("accessCondition")
    if access_condition:
        if access_condition["type"] == "IfMatch":
            headers[http_constants.HttpHeaders.IfMatch] = access_condition["condition"]
        else:
            headers[http_constants.HttpHeaders.IfNoneMatch] = access_condition["condition"]

    if options.get("indexingDirective"):
        headers[http_constants.HttpHeaders.IndexingDirective] = options["indexingDirective"]

    # set request consistency level - if session consistency, the client should be setting this on its own
    if options.get("consistencyLevel"):
        headers[http_constants.HttpHeaders.ConsistencyLevel] = options["consistencyLevel"]

    if options.get("enableScanInQuery"):
        headers[http_constants.HttpHeaders.EnableScanInQuery] = options["enableScanInQuery"]

    if options.get("offerType"):
        headers[http_constants.HttpHeaders.OfferType] = options["offerType"]

    if options.get("offerThroughput"):
        headers[http_constants.HttpHeaders.OfferThroughput] = options["offerThroughput"]

    if options.get("contentType"):
        headers[http_constants.HttpHeaders.ContentType] = options['contentType']

    if options.get("isQueryPlanRequest"):
        headers[http_constants.HttpHeaders.IsQueryPlanRequest] = options['isQueryPlanRequest']

    if options.get("supportedQueryFeatures"):
        headers[http_constants.HttpHeaders.SupportedQueryFeatures] = options['supportedQueryFeatures']

    if options.get("queryVersion"):
        headers[http_constants.HttpHeaders.QueryVersion] = options['queryVersion']

    if "partitionKey" in options:
        # if partitionKey value is Undefined, serialize it as [{}] to be consistent with other SDKs.
        if isinstance(options["partitionKey"], _Undefined):
            headers[http_constants.HttpHeaders.PartitionKey] = [{}]
        # If partitionKey value is Empty, serialize it as [], which is the equivalent sent for migrated collections
        elif isinstance(options["partitionKey"], _Empty):
            headers[http_constants.HttpHeaders.PartitionKey] = []
        # else serialize using json dumps method which apart from regular values will serialize None into null
        else:
            # single partitioning uses a string and needs to be turned into a list
            is_sequence_not_string = (isinstance(options["partitionKey"], Sequence) and
                                      not isinstance(options["partitionKey"], str))

            if is_sequence_not_string and options["partitionKey"]:
                pk_val = json.dumps(list(options["partitionKey"]), separators=(',', ':'))
            else:
                pk_val = json.dumps([options["partitionKey"]])
            headers[http_constants.HttpHeaders.PartitionKey] = pk_val

    if options.get("enableCrossPartitionQuery"):
        headers[http_constants.HttpHeaders.EnableCrossPartitionQuery] = options["enableCrossPartitionQuery"]

    if options.get("populateQueryMetrics"):
        headers[http_constants.HttpHeaders.PopulateQueryMetrics] = options["populateQueryMetrics"]

    if options.get("populateIndexMetrics"):
        headers[http_constants.HttpHeaders.PopulateIndexMetrics] = options["populateIndexMetrics"]

    if options.get("populateQueryAdvice"):
        headers[http_constants.HttpHeaders.PopulateQueryAdvice] = options["populateQueryAdvice"]

    if options.get("responseContinuationTokenLimitInKb"):
        headers[http_constants.HttpHeaders.ResponseContinuationTokenLimitInKb] = options[
            "responseContinuationTokenLimitInKb"]

    if options.get("priorityLevel"):
        headers[http_constants.HttpHeaders.PriorityLevel] = options["priorityLevel"]

    # formatdate guarantees RFC 1123 date format regardless of current locale
    headers[http_constants.HttpHeaders.XDate] = formatdate(timeval=None, localtime=False, usegmt=True)

    if cosmos_client_connection.master_key:
        resource_type = _internal_resourcetype(resource_type)
        authorization = _get_authorization_header(
            cosmos_client_connection, verb, path, resource_id, IsNameBased(resource_id), resource_type, headers
        )
        # urllib.quote throws when the input parameter is None
        if authorization:
            # -_.!~*'() are valid characters in url, and shouldn't be quoted.
            authorization = urllib_quote(authorization, "-_.!~*'()")
        headers[http_constants.HttpHeaders.Authorization] = authorization

    if verb == "patch":
        if not headers.get(http_constants.HttpHeaders.ContentType):
            headers[http_constants.HttpHeaders.ContentType] = (
                _runtime_constants.MediaTypes.JsonPatch
            )
    elif verb in ("post", "put"):
        if not headers.get(http_constants.HttpHeaders.ContentType):
            headers[http_constants.HttpHeaders.ContentType] = _runtime_constants.MediaTypes.Json

    if not headers.get(http_constants.HttpHeaders.Accept):
        headers[http_constants.HttpHeaders.Accept] = _runtime_constants.MediaTypes.Json

    if partition_key_range_id is not None:
        headers[http_constants.HttpHeaders.PartitionKeyRangeID] = partition_key_range_id

    if client_id is not None:
        headers[http_constants.HttpHeaders.ClientId] = client_id
    elif cosmos_client_connection and cosmos_client_connection.client_id:
        headers[http_constants.HttpHeaders.ClientId] = cosmos_client_connection.client_id

    if options.get("enableScriptLogging"):
        headers[http_constants.HttpHeaders.EnableScriptLogging] = options["enableScriptLogging"]

    if options.get("offerEnableRUPerMinuteThroughput"):
        headers[http_constants.HttpHeaders.OfferIsRUPerMinuteThroughputEnabled] = options[
            "offerEnableRUPerMinuteThroughput"
        ]

    if options.get("disableRUPerMinuteUsage"):
        headers[http_constants.HttpHeaders.DisableRUPerMinuteUsage] = options["disableRUPerMinuteUsage"]

    if options.get("continuation"):
        headers[http_constants.HttpHeaders.Continuation] = options["continuation"]

    if options.get("populatePartitionKeyRangeStatistics"):
        headers[http_constants.HttpHeaders.PopulatePartitionKeyRangeStatistics] = options[
            "populatePartitionKeyRangeStatistics"
        ]

    if options.get("populateQuotaInfo"):
        headers[http_constants.HttpHeaders.PopulateQuotaInfo] = options["populateQuotaInfo"]

    if options.get("maxIntegratedCacheStaleness"):
        headers[http_constants.HttpHeaders.DedicatedGatewayCacheStaleness] = options["maxIntegratedCacheStaleness"]

    if options.get("autoUpgradePolicy"):
        headers[http_constants.HttpHeaders.AutoscaleSettings] = options["autoUpgradePolicy"]

    if options.get("correlatedActivityId"):
        headers[http_constants.HttpHeaders.CorrelatedActivityId] = options["correlatedActivityId"]

    if options.get("throughputBucket"):
        headers[http_constants.HttpHeaders.ThroughputBucket] = options["throughputBucket"]

    if resource_type == "docs" and verb != "get":
        if "responsePayloadOnWriteDisabled" in options:
            responsePayloadOnWriteDisabled = options["responsePayloadOnWriteDisabled"]
        else:
            responsePayloadOnWriteDisabled = cosmos_client_connection.connection_policy.ResponsePayloadOnWriteDisabled

        if responsePayloadOnWriteDisabled:
            headers[http_constants.HttpHeaders.Prefer] = "return=minimal"

    # If it is an operation at the container level, verify the rid of the container to see if the cache needs to be
    # refreshed.
    if resource_type != 'dbs' and options.get(Constants.ContainerRID):
        headers[http_constants.HttpHeaders.IntendedCollectionRID] = options[Constants.ContainerRID]

    if resource_type == "":
        resource_type = http_constants.ResourceType.DatabaseAccount
    headers[http_constants.HttpHeaders.ThinClientProxyResourceType] = resource_type
    headers[http_constants.HttpHeaders.ThinClientProxyOperationType] = operation_type

    return headers

def resolve_initial_headers(
        default_headers: Mapping[str, Any],
        options: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """Return the header map a resource method should hand to ``GetHeaders``.

    A caller can pass ``initial_headers`` to a public method; ``build_options``
    stores it under ``initialHeaders``. ``GetHeaders`` starts from whatever map
    it is given, so the caller's headers have to be layered over the client's
    default headers here or they never reach the wire. The caller wins on a
    name collision, which is the point of passing them.

    Returns ``None`` when the caller supplied nothing, so the resource method
    keeps the existing "fall back to the client's default headers" behaviour.

    Written once and shared by the sync and async connections. Without it each
    connection merges the two maps itself, and the copies drift -- one gets the
    override order right and the other does not, with nothing failing to say so.
    A customer's routing or audit header then arrives on some calls and not
    others.

    :param default_headers: Client headers used when constructing an override map.
    :type default_headers: Mapping[str, Any]
    :param options: Request options that may contain initialHeaders.
    :type options: Mapping[str, Any] or None
    :return: Merged header mapping, or None when no nonempty override was supplied.
    :rtype: dict[str, Any] or None
    """
    initial_headers = (options or {}).get("initialHeaders")
    if not initial_headers:
        return None
    return {**default_headers, **initial_headers}


def _is_session_token_request(
        cosmos_client_connection: Union["CosmosClientConnection", "AsyncClientConnection"],
        headers: dict,
        request_object: "RequestObject") -> bool:
    consistency_level = headers.get(http_constants.HttpHeaders.ConsistencyLevel)
    # Figure out if consistency level for this request is session
    is_session_consistency = consistency_level == documents.ConsistencyLevel.Session

    # Verify that it is not a metadata request, and that it is either a read request, batch request, or an account
    # configured to use multiple write regions. Batch requests are special-cased because they can contain both read and
    # write operations, and we want to use session consistency for the read operations.
    return (is_session_consistency is True and not IsMasterResource(request_object.resource_type)
            and (documents._OperationType.IsReadOnlyOperation(request_object.operation_type)
                 or request_object.operation_type == "Batch"
                 or cosmos_client_connection._global_endpoint_manager.can_use_multiple_write_locations(request_object)))


def set_session_token_header(
        cosmos_client_connection: Union["CosmosClientConnection", "AsyncClientConnection"],
        headers: dict,
        path: str,
        request_object: "RequestObject",
        options: Mapping[str, Any],
        partition_key_range_id: Optional[str] = None) -> None:
    # set session token if required
    if _is_session_token_request(cosmos_client_connection, headers, request_object):
        # if there is a token set via option, then use it to override default
        if options.get("sessionToken"):
            headers[http_constants.HttpHeaders.SessionToken] = options["sessionToken"]
        else:
            # check if the client's default consistency is session (and request consistency level is same),
            # then update from session container
            if headers[http_constants.HttpHeaders.ConsistencyLevel] == documents.ConsistencyLevel.Session and \
                    cosmos_client_connection.session:
                # urllib_unquote is used to decode the path, as it may contain encoded characters
                path = urllib_unquote(path)
                # populate session token from the client's session container
                session_token = (
                    cosmos_client_connection.session.get_session_token(path,
                                                                options.get('partitionKey'),
                                                                cosmos_client_connection._container_properties_cache,
                                                                cosmos_client_connection._routing_map_provider,
                                                                partition_key_range_id,
                                                                options))
                if session_token != "":
                    headers[http_constants.HttpHeaders.SessionToken] = session_token

async def set_session_token_header_async(
        cosmos_client_connection: Union["CosmosClientConnection", "AsyncClientConnection"],
        headers: dict,
        path: str,
        request_object: "RequestObject",
        options: Mapping[str, Any],
        partition_key_range_id: Optional[str] = None) -> None:
    # set session token if required
    if _is_session_token_request(cosmos_client_connection, headers, request_object):
        # if there is a token set via option, then use it to override default
        if options.get("sessionToken"):
            headers[http_constants.HttpHeaders.SessionToken] = options["sessionToken"]
        else:
            # check if the client's default consistency is session (and request consistency level is same),
            # then update from session container
            if headers[http_constants.HttpHeaders.ConsistencyLevel] == documents.ConsistencyLevel.Session and \
                    cosmos_client_connection.session:
                # populate session token from the client's session container
                # urllib_unquote is used to decode the path, as it may contain encoded characters
                path = urllib_unquote(path)
                session_token = \
                    await cosmos_client_connection.session.get_session_token_async(path,
                                                                options.get('partitionKey'),
                                                                cosmos_client_connection._container_properties_cache,
                                                                cosmos_client_connection._routing_map_provider,
                                                                partition_key_range_id,
                                                                options)
                if session_token != "":
                    headers[http_constants.HttpHeaders.SessionToken] = session_token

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


def GenerateGuidId() -> str:
    """Gets a random GUID.

    Note that here we use python's UUID generation library. Basically UUID
    is the same as GUID when represented as a string.

    :return:
        The generated random GUID.
    :rtype: str
    """
    return str(uuid.uuid4())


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


def IsMasterResource(resourceType: str) -> bool:
    return resourceType in (
        http_constants.ResourceType.Offer,
        http_constants.ResourceType.Database,
        http_constants.ResourceType.Topology,
        http_constants.ResourceType.DatabaseAccount,
        http_constants.ResourceType.PartitionKeyRange,
        http_constants.ResourceType.Collection,
    )


def IsDatabaseLink(link: str) -> bool:
    """Finds whether the link is a database Self Link or a database ID based link

    :param str link: Link to analyze
    :return: True or False.
    :rtype: boolean
    """
    if not link:
        return False

    # trimming the leading and trailing "/" from the input string
    link = TrimBeginningAndEndingSlashes(link)

    # Splitting the link(separated by "/") into parts
    parts = link.split("/")

    if len(parts) != 2:
        return False

    # First part should be "dbs"
    if not parts[0] or not parts[0].lower() == "dbs":
        return False

    # The second part is the database id(ResourceID or Name) and cannot be empty
    if not parts[1]:
        return False

    return True


def IsItemContainerLink(link: str) -> bool:  # pylint: disable=too-many-return-statements
    """Finds whether the link is a document colllection Self Link or a document colllection ID based link

    :param str link: Link to analyze
    :return: True or False.
    :rtype: boolean
    """
    if not link:
        return False

    # trimming the leading and trailing "/" from the input string
    link = TrimBeginningAndEndingSlashes(link)

    # Splitting the link(separated by "/") into parts
    parts = link.split("/")

    if len(parts) != 4:
        return False

    # First part should be "dbs"
    if not parts[0] or not parts[0].lower() == "dbs":
        return False

    # Third part should be "colls"
    if not parts[2] or not parts[2].lower() == "colls":
        return False

    # The second part is the database id(ResourceID or Name) and cannot be empty
    if not parts[1]:
        return False

    # The fourth part is the document collection id(ResourceID or Name) and cannot be empty
    if not parts[3]:
        return False

    return True


def GetItemContainerInfo(self_link: str, alt_content_path: str, resource_id: str) -> Tuple[str, str]:
    """Given the self link and alt_content_path from the response header and
    result extract the collection name and collection id.

    Every response header has an alt-content-path that is the owner's path in
    ASCII. For document create / update requests, this can be used to get the
    collection name, but for collection create response, we can't use it.

    :param str self_link:
        Self link of the resource, as obtained from response result.
    :param str alt_content_path:
        Owner path of the resource, as obtained from response header.
    :param str resource_id:
        'id' as returned from the response result. This is only used if it is
        deduced that the request was to create a collection.
    :return: tuple of (collection rid, collection name)
    :rtype: tuple
    """

    self_link = TrimBeginningAndEndingSlashes(self_link) + "/"

    end_index = IndexOfNth(self_link, "/", 4)
    start_index = IndexOfNth(self_link, "/", 3)

    if start_index != -1 and end_index != -1:
        # parse only the collection rid from the path as it's unique across databases
        collection_rid = self_link[start_index + 1:end_index]

        if "colls" in self_link:
            # this is a collection request
            index_second_slash = IndexOfNth(alt_content_path, "/", 2)
            if index_second_slash == -1:
                collection_name = alt_content_path + "/colls/" + urllib_quote(resource_id)
                return collection_rid, collection_name
            collection_name = alt_content_path
            return collection_rid, collection_name
        raise ValueError(
            "Response Not from Server Partition, self_link: {0}, alt_content_path: {1}, id: {2}".format(
                self_link, alt_content_path, resource_id
            )
        )

    raise ValueError("Unable to parse document collection link from " + self_link)


def GetItemContainerLink(link: str) -> str:
    """Gets the document collection link.

    :param str link: Resource link
    :return: Document collection link.
    :rtype: str
    """
    link = TrimBeginningAndEndingSlashes(link) + "/"

    index = IndexOfNth(link, "/", 4)

    if index != -1:
        return link[0:index]
    raise ValueError("Unable to parse document collection link from " + link)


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
    """Split partition key paths into property names.

    :param paths: Slash-delimited paths. A quoted property name may contain a slash.
    :type paths: list[str]
    :return: The property names from all paths, in order.
    :rtype: list[str]
    """
    return parse_paths(paths)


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
    :raises ValueError: The value is negative or has an invalid integer representation.
    :raises TypeError: The type does not support integer conversion or comparison with zero.
    """
    int(max_integrated_cache_staleness)  # Will throw error if data type cant be converted to int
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
    """
    if isinstance(throughput, int):
        new_throughput_properties["content"]["offerThroughput"] = throughput
    else:
        try:
            max_throughput = throughput.auto_scale_max_throughput
            increment_percent = throughput.auto_scale_increment_percent
            if max_throughput is not None:
                new_throughput_properties['content']['offerAutopilotSettings']['maxThroughput'] = max_throughput
                if increment_percent is not None:
                    policy = new_throughput_properties['content']['offerAutopilotSettings'].setdefault(
                        'autoUpgradePolicy', {}
                    ).setdefault('throughputPolicy', {})
                    policy['incrementPercent'] = increment_percent
            if throughput.offer_throughput:
                new_throughput_properties["content"]["offerThroughput"] = throughput.offer_throughput
        except AttributeError as e:
            raise TypeError("offer_throughput must be int or an instance of ThroughputProperties") from e


def _internal_resourcetype(resource_type: str) -> str:
    """Partition key is used as the resource type for deleting all items by partition key in other SDKs,
    but the colls (collection) resource type needs to be sent for the feature to work. In order to keep it consistent
    with other SDKs, we switch it here.
    :param str resource_type: the resource type
    :return: the resource type after checking if we're doing partition key delete.
    :rtype: str
    """
    if resource_type.lower() == "partitionkey":
        return "colls"
    return resource_type


def _populate_batch_headers(current_headers: dict[str, Any]) -> None:
    current_headers[http_constants.HttpHeaders.IsBatchRequest] = True
    current_headers[http_constants.HttpHeaders.IsBatchAtomic] = True
    current_headers[http_constants.HttpHeaders.ShouldBatchContinueOnError] = False


def _format_batch_operations(
    operations: Sequence[Union[Tuple[str, Tuple[Any, ...]], Tuple[str, Tuple[Any, ...], dict[str, Any]]]]
) -> list[dict[str, Any]]:
    """Turn the caller's batch operations into the list the service expects.

    Each operation is ``(type, args)`` or ``(type, args, options)``. Create,
    upsert, read and delete take one argument; replace and patch take two.
    Each entry reads its own copy of the options, so entries can share a dictionary.
    ``if_match_etag`` takes precedence when both ETag options have a value.
    Only patch operations accept ``filter_predicate``.

    :param operations: The batch operations.
    :type operations: Sequence[tuple]
    :return: One dict per operation.
    :rtype: list[dict[str, Any]]
    :raises IndexError: An operation is missing its type or argument tuple.
    :raises ValueError: A batch entry contains more than three fields.
    :raises TypeError: A batch entry contains an option not supported by that operation.
    :raises AttributeError: An operation name is invalid or its argument count is incorrect.
    """
    final_operations = []
    for index, batch_operation in enumerate(operations):
        if len(batch_operation) > 3:
            raise ValueError(f"Too many fields at batch index {index}. Use (name, args) or (name, args, options).")
        try:
            operation_type = batch_operation[0]
            args = batch_operation[1]
        except IndexError as e:
            raise IndexError(f"Operation {index} in batch is missing a field.") from e
        try:
            kwargs = batch_operation[2].copy()  # type: ignore[misc]
        except IndexError:
            kwargs = {}

        name = operation_type.lower() if isinstance(operation_type, str) else None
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
            raise AttributeError(f"Invalid operation name or argument count at batch index {index}.")

        if_match_etag = kwargs.pop("if_match_etag", None)
        if_none_match_etag = kwargs.pop("if_none_match_etag", None)
        if kwargs:
            raise TypeError(f"Unsupported option {next(iter(kwargs))!r} for {name} at batch index {index}.")
        if if_match_etag is not None:
            operation["ifMatch"] = if_match_etag
        elif if_none_match_etag is not None:
            operation["ifNoneMatch"] = if_none_match_etag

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

def format_pk_range_options(query_options: Mapping[str, Any]) -> dict[str, Any]:
    """Formats the partition key range options to be used internally from the query ones.
    :param dict query_options: The query options being used.
    :return: The relevant partition key range options.
    :rtype: dict
    """
    pk_range_options: dict[str, Any] = {}
    if query_options is not None:
        if Constants.ContainerRID in query_options:
            pk_range_options[Constants.ContainerRID] = query_options[Constants.ContainerRID]
        if "excludedLocations" in query_options:
            pk_range_options["excludedLocations"] = query_options["excludedLocations"]
    return pk_range_options
