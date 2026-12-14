# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""
DESCRIPTION:
    Create and invoke a managed edge prompt agent on an enabled subscription, then
    create a second version without resending the cluster target, using the async client.

USAGE:
    python sample_agent_edge_maf_async.py

    From the azure-ai-projects package directory, install the SDK and sample dependencies:
        python -m pip install -e . aiohttp python-dotenv

    Set FOUNDRY_PROJECT_ENDPOINT, FOUNDRY_MODEL_NAME, EDGE_CLUSTER_BASE_URL,
    EDGE_EXTENSION_CLIENT_ID and EDGE_EXTENSION_TENANT_ID for your project and cluster.
    FOUNDRY_MODEL_NAME must name an existing cluster binding in the form
    <connection-name>/<model-name>, not a bare cloud deployment name.

    Each run creates a uniquely named disposable agent. Keep the printed name for
    an authorized operator to clean up. Deletion by agent name is not supported
    on this route because the cluster may have independently authored versions.
"""

import asyncio
import os
from uuid import uuid4

from dotenv import load_dotenv

from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import EdgeAgentTarget, EdgeMafHarness, PromptAgentDefinition
from azure.identity.aio import DefaultAzureCredential


async def main() -> None:
    load_dotenv()
    name = f"edge-sample-{uuid4().hex}"
    definition = PromptAgentDefinition(
        model=os.environ["FOUNDRY_MODEL_NAME"],
        instructions="Answer questions concisely.",
        harness=EdgeMafHarness(),
    )
    target = EdgeAgentTarget(
        cluster_base_url=os.environ["EDGE_CLUSTER_BASE_URL"],
        extension_client_id=os.environ["EDGE_EXTENSION_CLIENT_ID"],
        extension_tenant_id=os.environ["EDGE_EXTENSION_TENANT_ID"],
    )

    async with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"], credential=credential) as project,
    ):
        print(f"Disposable agent: {name}. Keep this name for authorized operator cleanup.")
        first = await project.agents.create_version(agent_name=name, definition=definition, edge_target=target)
        print(f"Created {first.name}, version {first.version}")
        async with project.get_openai_client() as openai:
            response = await openai.responses.create(
                input="What makes a lunar eclipse possible?",
                store=False,
                extra_body={
                    "agent_reference": {"type": "agent_reference", "name": first.name, "version": first.version}
                },
            )
            print(response.output_text)

        definition.instructions = "Answer questions in one sentence."
        second = await project.agents.create_version(agent_name=name, definition=definition)
        print(f"Created version {second.version} using the existing target")


if __name__ == "__main__":
    asyncio.run(main())
