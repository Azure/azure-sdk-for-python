# --------------------------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------------------------

from devtools_testutils.perfstress_tests import RandomStream, WriteStream

from ._test_base import _BlobTest


class DownloadTest(_BlobTest):
    def __init__(self, arguments):
        super().__init__(arguments)
        self.download_stream = WriteStream()

    async def setup(self):
        await super().setup()
        data = RandomStream(self.args.size)
        await self.async_blob_client.upload_blob(data, max_concurrency=8)

    def run_sync(self):
        stream = self.blob_client.download_blob(max_concurrency=self.args.max_concurrency)
        if self.args.download_method == "readinto":
            self.download_stream.reset()
            stream.readinto(self.download_stream)
        else:
            stream.readall()

    async def run_async(self):
        stream = await self.async_blob_client.download_blob(max_concurrency=self.args.max_concurrency)
        if self.args.download_method == "readinto":
            self.download_stream.reset()
            await stream.readinto(self.download_stream)
        else:
            await stream.readall()

    @staticmethod
    def add_arguments(parser):
        super(DownloadTest, DownloadTest).add_arguments(parser)
        parser.add_argument(
            "--download-method",
            choices=["readinto", "readall"],
            default="readinto",
            help="Consume the download using readinto or readall. Defaults to readinto.",
        )
