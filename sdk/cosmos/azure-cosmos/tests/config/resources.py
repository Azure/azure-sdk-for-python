# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Provision and clean up test resources using the client supplied by the caller."""

import asyncio
import random
import time

from azure.cosmos import CosmosRuntime, PartitionKey, exceptions
from azure.cosmos.http_constants import HttpHeaders, StatusCodes, SubStatusCodes

from config.account_discovery import read_account
from config.settings import TestSettings
from config import clients
from config.provisioning import (
    create_owned_container as create_owned_container,
    create_owned_database as create_owned_database,
)


CONTROL_PLANE_MAX_ATTEMPTS = 20
CONTROL_PLANE_MAX_BACKOFF_SECONDS = 15
CONTROL_PLANE_RETRY_STATUS_CODES = frozenset({408, 429, 449, 500, 503})


def check_aad_reads(container, *, key="aad-readiness", query=False, change_feed=False, read_feed=False,
                    multi_partition_change_feed=False):
    """Check the reads needed by this lane on a partition reserved for the probe."""
    try:
        container.read_item("aad-readiness", partition_key=key)
    except exceptions.CosmosResourceNotFoundError as error:
        if error.sub_status not in (0, None):
            raise
    if query:
        list(container.query_items("SELECT TOP 1 VALUE c.id FROM c", partition_key=key))
    if read_feed:
        next(iter(container.query_items("SELECT * FROM c", max_item_count=1)), None)
    if change_feed:
        next(container.query_items_change_feed(partition_key=key, start_time="Beginning", max_item_count=1).by_page(), None)
    if multi_partition_change_feed:
        # On the new, empty container, exercise every range and the resume request.
        feed = container.query_items_change_feed(start_time="Beginning")
        list(feed)
        token = feed.get_response_headers()["x-ms-continuation"]
        list(container.query_items_change_feed(continuation=token))


def account_regions():
    """Return the account's (write regions, read regions).

    Reads the account directly with the key, so setup works with the customer wheel,
    which has no test probes.
    """
    account = read_account(TestSettings.host, TestSettings.masterKey)
    return ([region["name"] for region in account.get("writableLocations", [])],
            [region["name"] for region in account.get("readableLocations", [])])


def wait_for_aad_reads(*, point_read_only=False):
    """Check the shared container used by the selected circuit-breaker lane."""
    container_id = (TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID if point_read_only
                    else TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID)
    _, reads = account_regions()
    if not reads:
        raise RuntimeError("Cannot check AAD permissions: the account returned no read regions")
    for region in reads:
        _probe_container(TestSettings.TEST_DATABASE_ID, container_id, query=not point_read_only,
                         change_feed=not point_read_only, preferred_locations=[region],
                         excluded_locations=[other for other in reads if other != region])


def _probe_container(database_id, container_id, *, preferred_locations=None, excluded_locations=None, **checks):
    # Do not warm the test client's metadata cache or consume its fault rules.
    with clients.create_data_client(runtime=CosmosRuntime.create(), timeout=15,
                                    preferred_locations=preferred_locations, excluded_locations=excluded_locations) as client:
        container = client.get_database_client(database_id).get_container_client(container_id)
        deadline = time.monotonic() + 30
        while True:
            try:
                check_aad_reads(container, **checks)
                return
            except exceptions.CosmosHttpResponseError as error:
                remaining = deadline - time.monotonic()
                # Setup only: a new container may not yet accept the data credential (403/5302)
                # or may not yet be available in the probed region (404/1013).
                if (error.status_code, error.sub_status) not in ((403, 5302), (404, 1013)) or remaining <= 0:
                    raise
                time.sleep(min(2, remaining))


def wait_for_container_aad(database_id, container_id, *, regions=None, targets=None, **checks):
    """Wait for the data credential to work on this newly created container.

    With ``regions`` and ``targets``, probe each target region separately; the
    other ``regions`` are excluded so the probe cannot be served elsewhere.
    """
    if TestSettings.data_auth_mode == "aad" and not TestSettings.is_emulator:
        if checks.get("multi_partition_change_feed") and targets is None:
            _, regions = account_regions()
            targets = regions
        if not targets:
            _probe_container(database_id, container_id, **checks)
            return
        for target in dict.fromkeys(targets):
            _probe_container(database_id, container_id, preferred_locations=[target],
                             excluded_locations=[region for region in regions if region != target], **checks)


async def wait_for_container_aad_async(database_id, container_id, **checks):
    if TestSettings.data_auth_mode == "aad" and not TestSettings.is_emulator:
        await asyncio.to_thread(wait_for_container_aad, database_id, container_id, **checks)


# Setup only: a new container may not yet exist in a secondary region (404/1013), and a data
# credential may not yet be accepted there (403/5302, 401/5007).
_REGION_NOT_READY = frozenset({(404, 1013), (403, 5302), (401, 5007)})


def wait_for_shared_containers_in_regions(*, timeout=120):
    """Wait until every account region serves the shared containers.

    New resources can take time to reach the other regions. Instead of sleeping for a fixed time,
    each region is read on its own (the other regions are excluded) until none returns a not-ready error.
    Does nothing on the emulator or on a single-region account.
    """
    if TestSettings.is_emulator:
        return
    writes, reads = account_regions()
    regions = list(dict.fromkeys([*writes, *reads]))
    if len(regions) < 2:
        return
    prefix_key = ["aad-readiness"] * len(TestSettings.TEST_CONTAINER_PREFIX_PARTITION_KEY)
    containers = (
        (TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID, "aad-readiness"),
        (TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID, "aad-readiness"),
        (TestSettings.TEST_SINGLE_PARTITION_PREFIX_PK_CONTAINER_ID, prefix_key),
        (TestSettings.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID, prefix_key),
    )
    deadline = time.monotonic() + timeout
    for region in regions:
        # Do not warm the test client's metadata cache or consume its fault rules.
        with clients.create_data_client(runtime=CosmosRuntime.create(), timeout=15, preferred_locations=[region],
                                        excluded_locations=[other for other in regions if other != region]) as client:
            database = client.get_database_client(TestSettings.TEST_DATABASE_ID)
            for container_id, key in containers:
                container = database.get_container_client(container_id)
                while True:
                    try:
                        check_aad_reads(container, key=key)
                        break
                    except exceptions.CosmosHttpResponseError as error:
                        remaining = deadline - time.monotonic()
                        if (error.status_code, error.sub_status) not in _REGION_NOT_READY or remaining <= 0:
                            raise
                        time.sleep(min(2, remaining))


def _control_plane_backoff(attempt, error):
    headers = getattr(error, "headers", None) or {}
    for header in (HttpHeaders.RetryAfterInMilliseconds, HttpHeaders.RetryAfter):
        raw = headers.get(header)
        if raw is None:
            continue
        try:
            hinted = float(raw) / 1000 if header == HttpHeaders.RetryAfterInMilliseconds else float(raw)
        except (TypeError, ValueError):
            continue
        return min(max(hinted, 0.1), CONTROL_PLANE_MAX_BACKOFF_SECONDS)
    backoff = min(0.5 * (2 ** attempt), CONTROL_PLANE_MAX_BACKOFF_SECONDS)
    return backoff * (0.5 + random.random() / 2)


def _should_retry_control_plane(error, attempt):
    return (
        error.status_code in CONTROL_PLANE_RETRY_STATUS_CODES
        and attempt < CONTROL_PLANE_MAX_ATTEMPTS - 1
    )


def retry_control_plane(operation, *args, **kwargs):
    """Retry a setup or cleanup call when the service returns a temporary error.

    The temporary errors are 408, 429, 449, 500 and 503. Do not use it for the
    operation under test.
    """
    for attempt in range(CONTROL_PLANE_MAX_ATTEMPTS):
        try:
            return operation(*args, **kwargs)
        except exceptions.CosmosHttpResponseError as error:
            if not _should_retry_control_plane(error, attempt):
                raise
            time.sleep(_control_plane_backoff(attempt, error))
    raise AssertionError("unreachable")  # pragma: no cover


async def retry_control_plane_async(operation, *args, **kwargs):
    """Async equivalent of retry_control_plane."""
    for attempt in range(CONTROL_PLANE_MAX_ATTEMPTS):
        try:
            return await operation(*args, **kwargs)
        except exceptions.CosmosHttpResponseError as error:
            if not _should_retry_control_plane(error, attempt):
                raise
            await asyncio.sleep(_control_plane_backoff(attempt, error))
    raise AssertionError("unreachable")  # pragma: no cover


def create_database_if_not_exist(client, *, settings=TestSettings):
    try:
        return retry_control_plane(
            client.create_database, settings.TEST_DATABASE_ID,
            offer_throughput=settings.THROUGHPUT_FOR_1_PARTITION,
        )
    except exceptions.CosmosResourceExistsError:
        return client.get_database_client(settings.TEST_DATABASE_ID)


def _create_container(database, identifier, partition_key, throughput):
    try:
        return retry_control_plane(
            database.create_container, id=identifier, partition_key=partition_key, offer_throughput=throughput,
        )
    except exceptions.CosmosResourceExistsError:
        container = database.get_container_client(identifier)
        for attempt in range(10):
            try:
                properties = retry_control_plane(container.read)
                break
            except exceptions.CosmosResourceNotFoundError as error:
                if error.sub_status != SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS or attempt == 9:
                    raise
                time.sleep(min(0.1 * 2**attempt, 1))
        if properties["partitionKey"]["paths"] != partition_key["paths"]:
            raise ValueError(f"Unexpected partition key for shared container {identifier}")
        return container


def create_single_partition_container_if_not_exist(database, *, settings=TestSettings):
    return _create_container(
        database, settings.TEST_SINGLE_PARTITION_CONTAINER_ID,
        PartitionKey(path="/" + settings.TEST_CONTAINER_PARTITION_KEY, kind="Hash"),
        settings.THROUGHPUT_FOR_1_PARTITION,
    )


def create_multi_partition_container_if_not_exist(database, *, settings=TestSettings):
    return _create_container(
        database, settings.TEST_MULTI_PARTITION_CONTAINER_ID,
        PartitionKey(path="/" + settings.TEST_CONTAINER_PARTITION_KEY, kind="Hash"),
        settings.THROUGHPUT_FOR_5_PARTITIONS,
    )


def create_single_partition_prefix_pk_container_if_not_exist(database, *, settings=TestSettings):
    return _create_container(
        database, settings.TEST_SINGLE_PARTITION_PREFIX_PK_CONTAINER_ID,
        PartitionKey(path=settings.TEST_CONTAINER_PREFIX_PARTITION_KEY_PATH, kind="MultiHash"),
        settings.THROUGHPUT_FOR_1_PARTITION,
    )


def create_multi_partition_prefix_pk_container_if_not_exist(database, *, settings=TestSettings):
    return _create_container(
        database, settings.TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID,
        PartitionKey(path=settings.TEST_CONTAINER_PREFIX_PARTITION_KEY_PATH, kind="MultiHash"),
        settings.THROUGHPUT_FOR_5_PARTITIONS,
    )


def try_delete_database(client, *, settings=TestSettings):
    try_delete_database_with_id(client, settings.TEST_DATABASE_ID)


def try_delete_database_with_id(client, database_id):
    """Delete the caller's owned database; only an already-deleted resource is ignored."""
    try:
        retry_control_plane(client.delete_database, database_id)
    except exceptions.CosmosHttpResponseError as error:
        if error.status_code != StatusCodes.NOT_FOUND:
            raise


async def try_delete_database_with_id_async(client, database_id):
    try:
        await retry_control_plane_async(client.delete_database, database_id)
    except exceptions.CosmosHttpResponseError as error:
        if error.status_code != StatusCodes.NOT_FOUND:
            raise
