# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Sync ``test_container_read_item_none_options`` test against the
``_backend="rust"`` path.

Source: ``tests/test_none_options.py``. The class name and method name
match the source (apart from the method's ``_rust`` suffix) so the parity reporter can
pair the two runs by
``(file basename, class name, method name)``. The other methods in the
source ``TestNoneOptions`` class cover ``create_item``, ``upsert_item``,
``replace_item``, etc.; they belong to their own operations' ``legacy/``
folders.

Self-contained: builds its own database + container in a fixture and
registers cleanup immediately after acquisition, including on setup failure.
Only the emulator case allows local defaults. The live case validates
the configured account before creating clients.

Run with::

    pytest --noconftest tests/read_item/sync/test_none_options.py -m cosmosEmulator -v
"""
import uuid

import pytest

from azure.cosmos import PartitionKey
from config.clients import create_data_client, create_setup_client
from common._rust_checks import assert_gateway_v2_read
from config.settings import TestSettings, check_gateway_v2_account


@pytest.fixture
def container(require_gateway_v2, request):
    if require_gateway_v2:
        check_gateway_v2_account(TestSettings.host)
    key_client = create_setup_client(_backend="rust")
    request.addfinalizer(key_client.close)
    client = create_data_client(_backend="rust")
    request.addfinalizer(client.close)
    db_id = "legacy_ri_none_opts_" + uuid.uuid4().hex
    container_id = "c_" + uuid.uuid4().hex[:8]
    key_database = key_client.create_database(db_id)
    request.addfinalizer(lambda: key_client.delete_database(db_id))
    print(f"\nOwned read-test database: {db_id}")
    key_database.create_container(id=container_id, partition_key=PartitionKey(path="/pk"))
    return client.get_database_client(db_id).get_container_client(container_id)


class TestNoneOptions:
    @pytest.mark.parametrize("require_gateway_v2", [
        pytest.param(False, marks=pytest.mark.cosmosEmulator, id="emulator"),
        pytest.param(True, marks=pytest.mark.cosmosGatewayV2, id="gateway-v2"),
    ])
    def test_container_read_item_none_options_rust(self, container, require_gateway_v2):
        """read_item accepts None for every optional argument.

        None means "not supplied". Customers commonly build one call site
        that passes every option through from their own config, leaving most
        of them None, so each must behave as if it had been omitted: no
        header, no error, and the item comes back unchanged.

        The options covered are session_token,
        initial_headers, max_integrated_cache_staleness_in_ms, priority and
        throughput_bucket.
        """
        # Source: tests/test_none_options.py::TestNoneOptions.test_container_read_item_none_options
        item = {"id": str(uuid.uuid4()), "pk": "pk-value", "value": 42}
        container.create_item(
            item,
            indexing_directive=None,
            enable_automatic_id_generation=False,
            session_token=None,
            initial_headers=None,
            priority=None,
            no_response=None,
            retry_write=None,
            throughput_bucket=None,
        )
        read_back = container.read_item(
            item["id"],
            partition_key=item["pk"],
            session_token=None,
            initial_headers=None,
            max_integrated_cache_staleness_in_ms=None,
            priority=None,
            throughput_bucket=None,
        )
        assert read_back["id"] == item["id"]
        if require_gateway_v2:
            assert_gateway_v2_read(read_back.get_response_headers())
