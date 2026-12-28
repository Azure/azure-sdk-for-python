# pylint: disable=too-many-lines,line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
# cSpell:disable

from test_base import TestBase  # , EnvVar, queryServicePreparer
import pytest

# from devtools_testutils import recorded_by_proxy
# from azure.ai.projects.models import PromptAgentDefinition


@pytest.mark.skip(reason="Not yet implemented")
class TestHostedAgents(TestBase):

    # @queryServicePreparer(EnvVar.foundry_project_endpoint)
    # @recorded_by_proxy
    def test_hosted_agent(self, **kwargs):
        # TODO: Add tests!
        pass
