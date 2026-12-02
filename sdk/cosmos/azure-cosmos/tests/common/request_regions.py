# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import re

from azure.cosmos.http_constants import ResourceType


def assert_request_regions(messages, client, expected):
    cache = client.client_connection._global_endpoint_manager.location_cache
    default = cache.default_regional_routing_context.get_primary()
    actual = set()
    for message in messages:
        if "Request URL:" not in message:
            continue
        url = message.replace("Request URL: '", "")
        resource = re.search(r"'x-ms-thinclient-proxy-resource-type':\s*'([^']+)'", url)
        if not resource or resource.group(1) == ResourceType.DatabaseAccount:
            continue
        if url.startswith(default):
            actual.add("Default")
        else:
            actual.update(name for endpoint, name in cache.account_locations_by_write_endpoints.items()
                          if url.startswith(endpoint))
    assert actual == set(expected)
