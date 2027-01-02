from azure.cosmos.aio import CosmosClient
import config
import asyncio

HOST = config.settings['host']
MASTER_KEY = config.settings['master_key']

# ----------------------------------------------------------------------------------------------------------
# Prerequisites -
#
# 1. An Azure Cosmos account -
#    https://azure.microsoft.com/documentation/articles/documentdb-create-account/
#
# 2. Microsoft Azure Cosmos PyPi package -
#    https://pypi.python.org/pypi/azure-cosmos/
# ----------------------------------------------------------------------------------------------------------
# Sample - demonstrates how to set the retry options for throttled requests.
#
# The service throttles a request (HTTP 429) when requests need more throughput than is provisioned.
# The SDK retries throttled requests for you. Two keywords change how it does this:
#
# 1. retry_throttle_total is the most times to retry a throttled request.
#    Use an integer from 0 to 2**32 - 1. Pass 0 if throttled requests should not be retried.
#
# 2. throttle_retry_wait_threshold_seconds sets a threshold for the total time
#    spent waiting between retries after HTTP 429 responses. If the next wait
#    would exceed it and retries remain, the client can still wait longer and
#    try once more. Use timeout to limit the whole operation.
#
# The SDK chooses how to retry connection failures and other errors itself. These keywords are not
# supported and raise TypeError, even with None: retry_total, retry_connect, retry_read, retry_status,
# retry_on_status_codes, retry_backoff_factor, retry_backoff_max, retry_fixed_interval, retry_mode.
#
# Note:
# While these options can be configured, the SDK by default already has retry mechanisms and we recommend to use those.
# ----------------------------------------------------------------------------------------------------------

async def change_connection_retry_policy_configs():
    async with CosmosClient(url=HOST, credential=MASTER_KEY, retry_throttle_total=9,
                            throttle_retry_wait_threshold_seconds=30) as client:
        print('Client initialized with custom retry options')


if __name__ == "__main__":
    asyncio.run(change_connection_retry_policy_configs())
