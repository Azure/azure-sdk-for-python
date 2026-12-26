# The MIT License (MIT)
# Copyright (c) 2021 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Iterable query results in the Azure Cosmos database service.
"""
import asyncio # pylint: disable=do-not-import-asyncio
import time

from azure.core.async_paging import AsyncPageIterator

from azure.cosmos._constants import _Constants, TimeoutScope
from azure.cosmos._execution_context.aio.base_execution_context import _DefaultQueryExecutionContext
from azure.cosmos import exceptions

# pylint: disable=protected-access


class QueryIterable(AsyncPageIterator):
    """Fetch pages of databases, containers, and other metadata.

    :param CosmosClientConnection client: Connection used to fetch the pages.
    :param dict options: Request options for each page.
    :param Callable fetch_function: Fetches a page of resources.
    :param str continuation_token: Token for resuming the listing, if supplied.
    """

    def __init__(self, client, options, fetch_function, continuation_token=None):
        self._client = client
        self._options = options
        if continuation_token:
            options['continuation'] = continuation_token
        self._ex_context = _DefaultQueryExecutionContext(client, options, fetch_function)

        super(QueryIterable, self).__init__(self._fetch_next, self._unpack, continuation_token=continuation_token)

    async def _unpack(self, block):
        continuation = None
        if self._client.last_response_headers:
            continuation = self._client.last_response_headers.get("x-ms-continuation") or \
                           self._client.last_response_headers.get('etag')
        if block:
            self._did_a_call_already = False
        return continuation, block

    async def _fetch_next(self, *args):  # pylint: disable=unused-argument
        """Return a block of results with respecting retry policy.

        This method only exists for backward compatibility reasons. (Because
        QueryIterable has exposed fetch_next_block api).

        :param Any args:
        :return: List of results.
        :rtype: list
        """
        timeout = self._options.get('timeout')
        if 'partitionKey' in self._options and asyncio.iscoroutine(self._options['partitionKey']):
            self._options['partitionKey'] = await self._options['partitionKey']

        # Check timeout before fetching next block

        if timeout and self._options.get(_Constants.TimeoutScope) != TimeoutScope.OPERATION:
            self._options[_Constants.OperationStartTime] = time.time()

        # Check timeout before fetching next block
        if timeout:
            elapsed = time.time() - self._options.get(_Constants.OperationStartTime)
            if elapsed >= timeout:
                raise exceptions.CosmosClientTimeoutError()

        block = await self._ex_context.fetch_next_block()

        if not block:
            raise StopAsyncIteration
        return block
