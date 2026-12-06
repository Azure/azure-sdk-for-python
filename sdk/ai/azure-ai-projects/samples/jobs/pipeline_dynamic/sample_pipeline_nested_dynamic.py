# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Combine a nested ``@pipeline`` and a ``@dynamic`` fan-out in one parent pipeline.

``text_subgraph`` is a nested Pipeline component whose steps are fixed at submission, as in
``samples/jobs/sample_pipeline_nested.py``. ``fan_out`` is a top-level dynamic node whose steps
are decided when it runs. The dynamic node must be a direct child of the submitted pipeline.
The nested graph keeps its file outputs internal because promoting a nested output to a
pipeline output is not supported yet.

Set FOUNDRY_PROJECT_ENDPOINT, JOB_COMPUTE_ID, JOB_ENVIRONMENT_IMAGE,
JOB_NODE_UAI_RESOURCE_ID, and JOB_INSTANCE_TYPE before running. The image must provide
``azure-ai-projects[dynamic]`` at the version used for authoring, and the user-assigned
identity must be able to register components in the project. Running this sample uploads
Code folders and submits a live pipeline job.
"""

import os
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.ai.projects.dsl import Input, Output, component, pipeline
from azure.identity import AzureCliCredential
from steps.shards import fan_out


@component
def produce(text: str, message: Output(type="uri_file")) -> None:  # type: ignore[valid-type]
    Path(message).write_text(text, encoding="utf-8")


@component
def normalize(message: Input(type="uri_file"), normalized: Output(type="uri_file")) -> None:  # type: ignore[valid-type]
    Path(normalized).write_text(Path(message).read_text(encoding="utf-8").strip().upper(), encoding="utf-8")


_RUNTIME = {
    "compute_id": os.environ["JOB_COMPUTE_ID"],
    "environment_image_reference": os.environ["JOB_ENVIRONMENT_IMAGE"],
    "user_assigned_identity_id": os.environ["JOB_NODE_UAI_RESOURCE_ID"],
    "instance_type": os.environ["JOB_INSTANCE_TYPE"],
}


@pipeline(**_RUNTIME)
def text_subgraph(text: str):
    first = produce(text=text)
    normalize(message=first.outputs.message)


@pipeline(**_RUNTIME)
def workflow(text: str, shard_count: str):
    text_subgraph(text=text)
    fan_out(shard_count=shard_count, label=text)


def main() -> None:
    job = workflow(text="hello", shard_count="2")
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
