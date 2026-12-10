# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Check that a client on an account with per-partition automatic failover reports it in the user agent."""

import unittest
import uuid

import pytest
import test_config

#cspell:ignore PPAF, ppaf

REGION_1 = test_config.TestConfig.WRITE_LOCATION
REGION_2 = test_config.TestConfig.READ_LOCATION
PK_VALUE = "pk1"

# These tests assume that the configured live account has one main write region and one secondary read region.

_ITEM_WRITE_HOOK_SKIP = ("Item writes do not accept a custom transport or a response hook, so this test "
                         "cannot read the user agent header from the response.")


@pytest.mark.cosmosPerPartitionAutomaticFailover
@pytest.mark.cosmosAADPerPartitionAutomaticFailover
class TestPerPartitionAutomaticFailover:
    host = test_config.TestConfig.host
    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID
    TEST_CONTAINER_MULTI_PARTITION_ID = test_config.TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID

    @pytest.mark.skip(reason=_ITEM_WRITE_HOOK_SKIP)
    def test_ppaf_user_agent_feature_flag(self):
        client = test_config.TestConfig.create_data_client_for_endpoint(
            self.host, read_consistency_strategy="Session", preferred_locations=[REGION_1, REGION_2])
        try:
            container = client.get_database_client(self.TEST_DATABASE_ID).get_container_client(
                self.TEST_CONTAINER_MULTI_PARTITION_ID)
            container.upsert_item(body={'id': str(uuid.uuid4()), 'pk': PK_VALUE, 'name': 'sample document',
                                        'key': 'value'},
                                  raw_response_hook=ppaf_user_agent_hook)
        finally:
            client.close()


def ppaf_user_agent_hook(raw_response):
    # The user agent ends with the feature flag for per-partition automatic failover.
    user_agent = raw_response.http_request.headers.get('user-agent')
    assert user_agent.endswith('| F3')


if __name__ == '__main__':
    unittest.main()
