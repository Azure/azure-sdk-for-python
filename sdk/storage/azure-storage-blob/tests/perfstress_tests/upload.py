# --------------------------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------------------------

from devtools_testutils.perfstress_tests import RandomStream
from devtools_testutils.perfstress_tests import AsyncRandomStream
from devtools_testutils.perfstress_tests import get_random_bytes

from ._test_base import _BlobTest


class UploadTest(_BlobTest):
    def __init__(self, arguments):
        super().__init__(arguments)
        if self.args.upload_method == "buffer":
            self.upload_data = get_random_bytes(self.args.size)
            self.upload_data_async = self.upload_data
        else:
            self.upload_data = RandomStream(self.args.size)
            self.upload_data_async = AsyncRandomStream(self.args.size)

    def run_sync(self):
        if self.args.upload_method == "stream":
            self.upload_data.reset()
        self.blob_client.upload_blob(
            self.upload_data, length=self.args.size, overwrite=True, max_concurrency=self.args.max_concurrency
        )

    async def run_async(self):
        if self.args.upload_method == "stream":
            self.upload_data_async.reset()
        await self.async_blob_client.upload_blob(
            self.upload_data_async, length=self.args.size, overwrite=True, max_concurrency=self.args.max_concurrency
        )

    @staticmethod
    def add_arguments(parser):
        super(UploadTest, UploadTest).add_arguments(parser)
        parser.add_argument(
            "--upload-method",
            choices=["stream", "buffer"],
            default="stream",
            help="Upload from a stream or a single bytes buffer. Defaults to stream.",
        )
