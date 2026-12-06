# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Submit a pipeline whose fan-out width is decided when the pipeline runs.

The ``fan_out`` step is a ``@dynamic`` function: when its node runs, it reads the resolved
``shard_count`` input and adds one ``process_shard`` node per shard. The service then runs
those nodes in place of the dynamic node.

Set FOUNDRY_PROJECT_ENDPOINT, JOB_COMPUTE_ID, JOB_ENVIRONMENT_IMAGE,
JOB_NODE_UAI_RESOURCE_ID, and JOB_INSTANCE_TYPE before running. The image must provide
``azure-ai-projects[dynamic]`` at the version used for authoring, and the user-assigned
identity must be able to register components in the project. Running this sample uploads
this folder as a Code asset and submits a live pipeline job.
"""

import os

from azure.ai.projects import AIProjectClient
from azure.ai.projects.dsl import pipeline
from azure.identity import AzureCliCredential
from steps.shards import fan_out


@pipeline(
    compute_id=os.environ["JOB_COMPUTE_ID"],
    environment_image_reference=os.environ["JOB_ENVIRONMENT_IMAGE"],
    user_assigned_identity_id=os.environ["JOB_NODE_UAI_RESOURCE_ID"],
    instance_type=os.environ["JOB_INSTANCE_TYPE"],
)
def workflow(shard_count: str, label: str):
    fan_out(shard_count=shard_count, label=label)


def main() -> None:
    job = workflow(shard_count="3", label="dynamic")
    with (
        AzureCliCredential() as credential,
        AIProjectClient(
            endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            credential=credential,
            allow_preview=True,
            retry_total=0,
        ) as client,
    ):
        created = client.pipeline_jobs.create_or_update(job, experiment_name="pipeline_samples")
        print(f"Submitted {created.name}: {created.id} (status: {created.status})")
        studio = (created.services or {}).get("Studio")
        if studio is not None:
            print(f"Portal: {studio.endpoint}")


if __name__ == "__main__":
    main()
