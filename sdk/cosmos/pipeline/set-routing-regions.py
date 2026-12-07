# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import os

from azure.cosmos import CosmosClient, _rust


def routing_regions(topology):
    if not topology or not topology[0]:
        raise ValueError("The fixed multi-region account returned no writable region.")
    writes, reads = topology
    primary = writes[0]
    candidates = writes if len(writes) > 1 else reads
    for region in candidates:
        if region.replace(" ", "").casefold() != primary.replace(" ", "").casefold():
            return primary, region
    raise ValueError("The fixed multi-region account returned no distinct second region.")


if __name__ == "__main__":
    with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        topology = _rust._debug_cached_account_regions(client._adapter._ensure_driver_handle())
    primary, secondary = routing_regions(topology)
    print(f"##vso[task.setvariable variable=WRITE_LOCATION]{primary}")
    print(f"##vso[task.setvariable variable=READ_LOCATION]{secondary}")
