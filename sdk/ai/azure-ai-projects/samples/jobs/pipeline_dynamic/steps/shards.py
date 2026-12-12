# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Import-safe dynamic fan-out steps; the pipeline submissions live in the sample scripts.

The dynamic node imports this module inside the job, so it must not read submission-time
settings such as environment variables at import time.
"""

from azure.ai.projects.dsl import component, dynamic


@component(code="..")
def process_shard(shard: str, label: str) -> None:
    print(f"{label}: processing shard {int(shard)}")


@dynamic(code="..")
def fan_out(shard_count: str, label: str) -> None:
    # shard_count.result() is the value resolved when the pipeline runs, so the
    # number of process_shard nodes is decided at runtime rather than at submission.
    for shard in range(int(shard_count.result())):
        process_shard(shard=str(shard), label=label)
