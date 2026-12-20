# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Check or sweep one measurement namespace in a short process outside the measured run.

Bounded writes with WORKLOAD_OWNED_INVENTORY=external run no namespace query.
Run --check-empty before the workload and --sweep after it, with the manifest
from profiling_restore_orders.py --initialize. Finding items requires a query;
running it here keeps that query out of the measured process.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from azure.core import MatchConditions
from azure.cosmos.aio import CosmosClient

from profiling_restore_orders import load_manifest, restoration_config, validate_owned_order
from workload_isolation import NamespaceClaim
import workload_configs as config
import workload_utils as utils

_QUERY = "SELECT * FROM c WHERE STARTSWITH(c.id, @prefix)"


async def _owned(container, namespace, extra):
    return [item async for item in container.query_items(
        _QUERY, parameters=[{"name": "@prefix", "value": f"order-{namespace}-"}],
        **extra,
    )]


async def inspect_namespace(container, namespace, *, sweep, extra=None):
    extra = extra or {}
    if not sweep:
        return await _inspect(container, namespace, sweep, extra)
    claim = NamespaceClaim(namespace)
    await claim.acquire(container, extra)
    try:
        return await _inspect(container, namespace, sweep, extra)
    finally:
        await claim.release(container, extra)


async def _inspect(container, namespace, sweep, extra):
    items = await _owned(container, namespace, extra)
    # Validate the full inventory before any delete; never touch baseline orders.
    for item in items:
        validate_owned_order(item, namespace)
    if items and not sweep:
        raise RuntimeError(f"Measurement namespace is not empty ({len(items)} items)")
    for item in items:
        await container.delete_item(
            item["id"], partition_key=item["id"], etag=item["_etag"],
            match_condition=MatchConditions.IfNotModified, **extra,
        )
    remaining = await _owned(container, namespace, extra)
    if remaining:
        raise RuntimeError(f"Owned measurement items remain after the sweep ({len(remaining)})")
    return {"status": "verified", "mode": "sweep" if sweep else "check-empty",
            "found": len(items), "deleted": len(items) if sweep else 0}


async def _run(manifest, sweep):
    if not os.environ.get("COSMOS_KEY"):
        raise ValueError("The namespace check requires COSMOS_KEY")
    target = manifest["target"]
    async with CosmosClient(
        os.environ["COSMOS_URI"], os.environ["COSMOS_KEY"],
        preferred_locations=config.PREFERRED_LOCATIONS,
        excluded_locations=config.CLIENT_EXCLUDED_LOCATIONS,
    ) as client:
        container = client.get_database_client(target["database"]).get_container_client(target["container"])
        return await inspect_namespace(
            container, manifest["namespace"], sweep=sweep,
            extra=utils._extra_kwargs(config.REQUEST_EXCLUDED_LOCATIONS),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument(
        "--confirm-target", nargs=3, required=True, metavar=("ENDPOINT", "DATABASE", "CONTAINER"),
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check-empty", action="store_true", help="Fail unless the namespace has no items")
    mode.add_argument("--sweep", action="store_true", help="Delete every owned item, then verify none remain")
    args = parser.parse_args()
    manifest = load_manifest(args.manifest, restoration_config(os.environ, args.confirm_target))
    print(json.dumps(asyncio.run(_run(manifest, args.sweep))))


if __name__ == "__main__":
    main()
