# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
import unittest
import uuid
import re
from typing import Optional, Any

import test_config
import pytest
from azure.cosmos import CosmosClient
from test_cosmos_http_logging_policy import create_logger


@pytest.mark.cosmosEmulator
class TestUserAgent(unittest.TestCase):
    """Python User Agent Prefix/Suffix Tests (sync)."""

    client: Optional[CosmosClient] = None
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

    def _check(self, user_agent_kw: dict[str, Any]) -> None:
        with CosmosClient(self.host, self.masterKey, **user_agent_kw) as client:
            client.get_database_account()
            created_database = client.get_database_client(test_config.TestConfig.TEST_DATABASE_ID)
            assert created_database.read()['id'] == created_database.id

    def test_user_agent_special_characters(self):
        # Values cover normal, accented, apostrophe, unicode, and spaces / symbols
        user_agents = ["TestUserAgent", "TéstUserAgent's", "UserAgent with space$%_^()*&"] # cspell:disable-line
        for ua in user_agents:
            # Prefix usage
            self._check({'user_agent': ua})
            if ua == "TestUserAgent":
                self._check({'user_agent_suffix': ua})
            else:
                with pytest.raises(ValueError, match="user_agent_suffix"):
                    self._check({'user_agent_suffix': ua})

        # Explicit negative test for disallowed unicode (same logic as previous unicode test)
        bad = "UnicodeChar鱀InUserAgent"  # expecting potential encode issues when used as prefix
        with pytest.raises(UnicodeEncodeError):
            self._check({'user_agent': bad})
        with pytest.raises(UnicodeEncodeError):
            self._check({'user_agent_suffix': bad})

    def test_user_agent_with_features(self):
        def _run_case(use_suffix: bool) -> None:
            user_agent_value = "customString"
            mock_handler = test_config.MockHandler()
            logger = create_logger("testloggerdefault_sync", mock_handler)
            previous_env = test_config.set_environment_variables(AZURE_COSMOS_ENABLE_CIRCUIT_BREAKER="True")
            try:
                kwargs: dict[str, Any] = {"logger": logger}
                if use_suffix:
                    kwargs["user_agent_suffix"] = user_agent_value
                else:
                    kwargs["user_agent"] = user_agent_value
                self.client = CosmosClient(self.host, self.masterKey, **kwargs)
                created_database = self.client.get_database_client(test_config.TestConfig.TEST_DATABASE_ID)
                container = created_database.get_container_client(test_config.TestConfig.TEST_SINGLE_PARTITION_CONTAINER_ID)
                container.create_item(body={"id": "testItem" + str(uuid.uuid4()), "content": "testContent"})
                container.create_item(body={"id": "testItem" + str(uuid.uuid4()), "content": "testContent"})
            finally:
                test_config.restore_environment_variables(previous_env)

            # Examine log messages for User-Agent header
            for log_message in mock_handler.messages:
                msg = log_message.message
                if msg.startswith("Request URL:"):
                    m = re.search(r"'User-Agent':\s*'([^']+)'", msg, re.MULTILINE)
                    if m:
                        ua = m.group(1)
                        if use_suffix:
                            # Suffix case: SDK core first then suffix at end
                            assert ua.startswith("azsdk-python-cosmos")
                            assert ua.endswith("customString | F2")
                        else:
                            # Prefix case: custom part first
                            assert ua.startswith("customString azsdk-python-cosmos")
                            assert ua.endswith("| F2")

        _run_case(False)  # prefix scenario
        _run_case(True)   # suffix scenario

    def test_user_agent_overwrite_does_not_leak_sync(self):
        """Regression test: user_agent_overwrite must not leak into the HTTP transport kwargs.
        """
        # user_agent + user_agent_overwrite=True at client level
        self._check({'user_agent': 'MyApp/1.0', 'user_agent_overwrite': True})
        # user_agent + user_agent_overwrite=False at client level
        self._check({'user_agent': 'MyApp/1.0', 'user_agent_overwrite': False})
        # user_agent_suffix + user_agent_overwrite=True at client level
        self._check({'user_agent_suffix': 'MyApp-1', 'user_agent_overwrite': True})
        # user_agent_suffix + user_agent_overwrite=False at client level
        self._check({'user_agent_suffix': 'MyApp-1', 'user_agent_overwrite': False})
        # user_agent_overwrite=True alone (no custom user_agent string)
        self._check({'user_agent_overwrite': True})
        # user_agent_overwrite=False alone
        self._check({'user_agent_overwrite': False})


if __name__ == '__main__':
    unittest.main()
