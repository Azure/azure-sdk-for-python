# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Look up the offer using the resource self link, then optionally replace it."""
from copy import deepcopy
from collections.abc import Mapping
from typing import Union

from .._base import _deserialize_throughput, _replace_throughput
from .._backend._resource_request import (
    nested_options, notify, prepare, request, request_async, resource_options, ResourceLog, validate_hook,
)
from .._cosmos_responses import CosmosDict, CosmosList
from ..exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError
from ..http_constants import SubStatusCodes
from ..offer import ThroughputProperties


class OfferOperation:
    def __init__(self, proxy, throughput, hook, kwargs, *, replace):
        self.connection = proxy.client_connection
        self.container = hasattr(proxy, "container_link")
        self.link = proxy.container_link if self.container else proxy.database_link
        self.throughput = throughput
        self.replace = replace
        if replace:
            validate_replacement_throughput(throughput)
        self.hook = hook
        validate_hook(hook)
        operation = "replace_throughput" if replace else "get_throughput"
        for options in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options"), kwargs.get("options")):
            if isinstance(options, Mapping):
                for name, alias in (("session_token", "sessionToken"), ("max_item_count", "maxItemCount"),
                                    ("priority", "priorityLevel"), ("throughput_bucket", "throughputBucket"),
                                    ("read_consistency_strategy", "read_consistency_strategy")):
                    if name in options or alias in options:
                        raise TypeError(f"{operation}() does not support the '{name}' option.")
        self.nested = nested_options(self.connection, kwargs)
        self.options = resource_options(kwargs)
        self.kwargs = dict(kwargs, _resource_deadline=self.nested["_resource_deadline"])
        self.log = ResourceLog(self.connection, kwargs, operation)
        self.kwargs["_resource_log"] = self.log
        prepare(self.connection, operation, self.link, None, self.options, self.kwargs)

    def cached(self, proxy):
        if self.container:
            return self.connection._container_properties_cache.get(self.link)  # pylint: disable=protected-access
        return proxy._properties  # pylint: disable=protected-access

    def lookup(self, properties):
        if self.container:
            self.options["containerRID"] = properties["_rid"]
        query = {"query": "SELECT * FROM root r WHERE r.resource=@link",
                 "parameters": [{"name": "@link", "value": properties["_self"]}]}
        return self.connection, "get_throughput", self.link, query, self.options, self.kwargs

    def replacement(self, offer):
        updated = deepcopy(offer)
        _replace_throughput(self.throughput, updated)
        return self.connection, "replace_throughput", self.link, updated, self.options, self.kwargs

    @staticmethod
    def offers(envelope):
        offers = envelope.get("Offers")
        if not isinstance(offers, list) or not all(isinstance(offer, dict) for offer in offers):
            raise ValueError("The throughput response did not contain a valid list of offers.")
        return offers

    def finish(self, response):
        headers = response.get_response_headers()
        if self.replace:
            body = response
            offer = response
        else:
            body = CosmosList(response["Offers"], response_headers=headers)
            offer = CosmosDict(body[0], response_headers=headers)
        result = _deserialize_throughput([offer])
        notify(self.hook, headers.copy(), deepcopy(body))
        return result

    def recoverable(self, error):
        return self.container and (error.status_code, error.sub_status) in {
            (400, SubStatusCodes.COLLECTION_RID_MISMATCH), (404, SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND),
        }

    def missing_error(self):
        sub_status = SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND if self.container else None
        return CosmosResourceNotFoundError(status_code=404, sub_status=sub_status,
                                           message=f"Could not find ThroughputProperties for {self.link}")


def throughput_operation(proxy, throughput, hook, kwargs, *, replace=False):
    op = OfferOperation(proxy, throughput, hook, kwargs, replace=replace)
    with op.log:
        properties = op.cached(proxy) or (
            proxy._get_properties(**op.nested) if op.container else proxy.read(**op.nested)  # pylint: disable=protected-access
        )
        for attempt in range(2):
            stale = None
            try:
                offers = request(*op.lookup(properties))
            except CosmosHttpResponseError as error:
                if attempt or not op.recoverable(error):
                    raise
                stale = error
            else:
                if op.offers(offers):
                    return op.finish(request(*op.replacement(offers["Offers"][0])) if replace else offers)
            if attempt or not op.container:
                break
            refreshed = proxy.read(**op.nested)
            if refreshed["_rid"] == properties["_rid"]:
                if stale:
                    raise stale
                break
            properties = refreshed
        raise op.missing_error()


async def throughput_operation_async(proxy, throughput, hook, kwargs, *, replace=False):
    op = OfferOperation(proxy, throughput, hook, kwargs, replace=replace)
    with op.log:
        properties = op.cached(proxy) or await (
            proxy._get_properties(**op.nested) if op.container else proxy.read(**op.nested)  # pylint: disable=protected-access
        )
        for attempt in range(2):
            stale = None
            try:
                offers = await request_async(*op.lookup(properties))
            except CosmosHttpResponseError as error:
                if attempt or not op.recoverable(error):
                    raise
                stale = error
            else:
                if op.offers(offers):
                    return op.finish(await request_async(*op.replacement(offers["Offers"][0])) if replace else offers)
            if attempt or not op.container:
                break
            refreshed = await proxy.read(**op.nested)
            if refreshed["_rid"] == properties["_rid"]:
                if stale:
                    raise stale
                break
            properties = refreshed
        raise op.missing_error()


def validate_replacement_throughput(
    throughput: Union[int, ThroughputProperties],
) -> None:
    """Check the new throughput before any request is sent.

    It must be an int or ThroughputProperties, and cannot set both a manual
    value and autoscale values. ThroughputProperties must set a manual value or
    a maximum autoscale throughput; otherwise the replace would change nothing.

    :param int or azure.cosmos.ThroughputProperties throughput: Replacement manual or autoscale settings.
    :return: None.
    :rtype: None
    """
    if isinstance(throughput, bool) or not isinstance(throughput, (int, ThroughputProperties)):
        raise TypeError(
            "offer_throughput must be int or an instance of ThroughputProperties"
        )
    if isinstance(throughput, ThroughputProperties):
        if throughput.offer_throughput is not None and (
            throughput.auto_scale_max_throughput is not None
            or throughput.auto_scale_increment_percent is not None
        ):
            raise ValueError(
                "Manual and autoscale throughput settings cannot be combined"
            )
        if throughput.offer_throughput is None and throughput.auto_scale_max_throughput is None:
            if throughput.auto_scale_increment_percent is not None:
                raise ValueError(
                    "auto_scale_increment_percent needs auto_scale_max_throughput. "
                    "Pass the maximum autoscale throughput with the increment percent."
                )
            raise ValueError(
                "ThroughputProperties must set offer_throughput or auto_scale_max_throughput."
            )
