# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------

"""
DESCRIPTION:
    This sample demonstrates how to authorize an OAuth2 project connection that an agent uses,
    on behalf of the signed-in user, with the asynchronous AIProjectClient. It uses the preview
    `get_authorization`, `grant_authorization`, and `revoke_authorization` operations on the
    `agents` sub-client.

    An authorization is scoped to the agent, the user, and the connection, not to a session. A
    client can therefore authorize the user's connection before it starts a conversation with the
    agent, so that the agent's tools can call the connected service as that user.

    The connection authorization operations accept only a user token issued for the agent's
    Blueprint. Tokens for the Foundry resource, which AIProjectClient requests by default, are
    rejected with HTTP 403. The sample reads the Blueprint client ID from the agent, then creates
    a second AIProjectClient that requests Blueprint tokens through `credential_scopes`.

    Prerequisites:
    1) An agent whose tools use an OAuth2 project connection. For example, an MCP tool whose
       `project_connection_id` references a GitHub OAuth2 connection.
    2) Agent Blueprint access enabled on the agent endpoint. Its `authorization_schemes` must
       include `{"type": "AgentBlueprint"}`, in addition to the schemes the endpoint already has.
       See https://learn.microsoft.com/azure/foundry/agents/how-to/configure-agent-endpoint-authorization
    3) Consent, granted once, for your client to request a Blueprint token. The sample prints the
       Blueprint client ID. With Azure CLI sign-in, run:
           az login --tenant <tenant-id> --scope "api://<blueprint-client-id>/access_agent"
       If your tenant requires administrator approval, ask an administrator to grant consent, or
       have an owner of the Blueprint pre-authorize your client application.

    The sample prints a sign-in link and waits for you to open it and authorize the connection.
    It then revokes the authorization that it granted.

USAGE:
    python sample_agent_connection_authorization_async.py

    Before running the sample:

    pip install "azure-ai-projects>=2.12.0" python-dotenv aiohttp

    Set these environment variables with your own values:
    1) FOUNDRY_PROJECT_ENDPOINT - The Azure AI Project endpoint, as found in the Overview
       page of your Microsoft Foundry portal.
    2) FOUNDRY_AGENT_NAME - The name of an existing agent that meets the prerequisites above.
    3) OAUTH2_CONNECTION_NAME - The name, not the full resource ID, of the OAuth2 project
       connection that the agent uses. For example, "github-mcp-oauth2".
"""

import asyncio
import os
import time

from dotenv import load_dotenv

from azure.identity.aio import DefaultAzureCredential
from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import ConnectionAuthorizationStatus

load_dotenv()

endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
agent_name = os.environ["FOUNDRY_AGENT_NAME"]
connection_name = os.environ["OAUTH2_CONNECTION_NAME"]

# How long to wait for you to finish signing in.
sign_in_timeout_seconds = 300


async def main() -> None:
    async with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=endpoint, credential=credential) as project_client,
    ):
        # Reading the agent uses the default token for the Foundry resource.
        agent = await project_client.agents.get(agent_name=agent_name)
        schemes: list[str] = []
        if agent.agent_endpoint and agent.agent_endpoint.authorization_schemes:
            schemes = [scheme.type for scheme in agent.agent_endpoint.authorization_schemes]
        if agent.blueprint is None or "AgentBlueprint" not in schemes:
            raise RuntimeError(
                f"Enable Agent Blueprint access on agent '{agent_name}' first. "
                f"Its endpoint authorization schemes are {schemes}."
            )
        print(f"Agent '{agent_name}' uses the Blueprint with client ID {agent.blueprint.client_id}")

        # The connection authorization operations accept only a token issued for the agent's Blueprint.
        blueprint_scope = f"api://{agent.blueprint.client_id}/.default"
        async with AIProjectClient(
            endpoint=endpoint, credential=credential, credential_scopes=[blueprint_scope]
        ) as blueprint_client:

            # While the status is `authorization_required`, the service returns a Retry-After header.
            # Don't poll faster than it allows.
            retry_after_seconds = 5

            def read_retry_after(response) -> None:
                nonlocal retry_after_seconds
                retry_after_seconds = int(response.http_response.headers.get("Retry-After", retry_after_seconds))

            # Getting an authorization is read-only. It never creates a sign-in link or a grant.
            authorization = await blueprint_client.agents.get_authorization(
                agent_name=agent_name, connection=connection_name, raw_response_hook=read_retry_after
            )
            print(f"Connection '{authorization.connection}' status: {authorization.status}")

            granted = False
            try:
                if authorization.status == ConnectionAuthorizationStatus.AUTHORIZATION_REQUIRED:
                    # Each grant call can return a new sign-in link. Always use the latest one.
                    authorization = await blueprint_client.agents.grant_authorization(
                        agent_name=agent_name, connection=connection_name
                    )
                    granted = True

                    # The sign-in link is a short-lived secret. Show it only to the signed-in user, and never log it.
                    print("Open this link in your browser, and sign in to authorize the connection:")
                    print(authorization.url)
                    if authorization.expires_at:
                        print(f"The link expires at {authorization.expires_at}.")

                    deadline = time.monotonic() + sign_in_timeout_seconds
                    while authorization.status != ConnectionAuthorizationStatus.AUTHORIZED:
                        if time.monotonic() > deadline:
                            raise TimeoutError("The connection wasn't authorized in time. Run the sample again.")
                        await asyncio.sleep(retry_after_seconds)
                        authorization = await blueprint_client.agents.get_authorization(
                            agent_name=agent_name, connection=connection_name, raw_response_hook=read_retry_after
                        )
                        print(f"Connection '{authorization.connection}' status: {authorization.status}")

                print(f"The agent can now use connection '{connection_name}' on your behalf.")
            finally:
                if granted:
                    # Revoking stops the agent from using your credential for the connection. It succeeds even
                    # when no authorization exists. Remove this step to keep the connection authorized.
                    await blueprint_client.agents.revoke_authorization(
                        agent_name=agent_name, connection=connection_name
                    )
                    authorization = await blueprint_client.agents.get_authorization(
                        agent_name=agent_name, connection=connection_name
                    )
                    print(f"Revoked the authorization. Connection '{connection_name}' status: {authorization.status}")


if __name__ == "__main__":
    asyncio.run(main())
