# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import pytest

from azure.cosmos.aio import ContainerProxy
from upsert_item.sync.test_retryable_writes import WRITE_OPERATIONS, write_container

pytestmark = pytest.mark.cosmosEmulator


@pytest.mark.asyncio
@pytest.mark.parametrize("operation,arguments", WRITE_OPERATIONS)
@pytest.mark.parametrize("option,value", [("retry_write", 2), ("availability_strategy", False)])
async def test_single_item_write_rejects_retry_write_and_availability_strategy_async(
        operation, arguments, option, value):
    container = write_container(ContainerProxy)
    with pytest.raises(TypeError, match=rf"{operation}\(\) does not support option '{option}'"):
        await getattr(container, operation)(**arguments, **{option: value})
