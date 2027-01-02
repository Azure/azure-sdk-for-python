# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check for 500 RU/s before starting an import.

Point samples/config.py at a test container with dedicated manual throughput
of 400 RU/s. This sample raises it to 500 RU/s, which can increase your bill.
Restore the original setting after the demo. No items are imported.

Run python throughput_before_import.py or python throughput_before_import.py --async.
If the change is pending, rerun the same command from the same directory.
Use a separate working directory for each import job.
"""

import argparse
import asyncio
from pathlib import Path

from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

import config

REQUIRED_RU_PER_SECOND = 500
CHECKPOINT = Path("import-throughput.token")


def show_charge(details):
    if details.operation_name in ("begin_replace_throughput", "read_offer"):
        print(f"{details.operation_name}: {details.request_charge} RU")


def ready(settings):
    if settings is None or settings.offer_throughput is None:
        raise ValueError("Use a test container with dedicated manual throughput.")
    print(f"Current throughput: {settings.offer_throughput} RU/s")
    return settings.offer_throughput >= REQUIRED_RU_PER_SECOND


def change_options(current):
    if current is not None and current.is_replace_pending:
        if not CHECKPOINT.exists():
            raise RuntimeError("A throughput change is already pending. Rerun after it finishes.")
        return {"continuation_token": CHECKPOINT.read_text(encoding="utf-8")}

    # Another administrator may have completed a different change since we saved the token.
    can_import = ready(current)
    CHECKPOINT.unlink(missing_ok=True)
    return None if can_import else {"throughput": REQUIRED_RU_PER_SECOND}


def finished(poller):
    if poller.done():
        return True

    # A wait timeout does not cancel the change. Restart with the same token.
    if not CHECKPOINT.exists():
        CHECKPOINT.write_text(poller.continuation_token(), encoding="utf-8")
    print("Change pending. Rerun this command to resume before importing.")
    return False


def check_result(result):
    # This total already includes the events above. Resuming starts a new total.
    print(f"Throughput poller total for this run: {result.diagnostics.request_charge} RU")
    if not ready(result):
        raise RuntimeError("Import blocked: the container needs at least 500 RU/s.")
    CHECKPOINT.unlink(missing_ok=True)


def run_sample():
    settings = config.settings
    with CosmosClient(settings["host"], settings["master_key"], diagnostics_handler=show_charge) as client:
        database = client.get_database_client(settings["database_id"])
        container = database.get_container_client(settings["container_id"])
        options = change_options(container.get_throughput())
        if options is None:
            return True

        poller = container.begin_replace_throughput(**options)
        poller.wait(timeout=30)
        if not finished(poller):
            return False
        check_result(poller.result())
        return True


async def run_sample_async():
    settings = config.settings
    async with AsyncCosmosClient(settings["host"], settings["master_key"], diagnostics_handler=show_charge) as client:
        database = client.get_database_client(settings["database_id"])
        container = database.get_container_client(settings["container_id"])
        options = change_options(await container.get_throughput())
        if options is None:
            return True

        poller = await container.begin_replace_throughput(**options)
        await poller.wait(timeout=30)
        if not finished(poller):
            return False
        check_result(await poller.result())
        return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--async", dest="use_async", action="store_true")
    args = parser.parse_args()
    can_import = asyncio.run(run_sample_async()) if args.use_async else run_sample()
    if can_import:
        print("The import can start.")
