# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

"""Offline smoke tests for the installed extension wheel."""

import sysconfig
import unittest
from importlib.metadata import distribution, version

from azure.storage.extensions import transfer
from azure.storage.extensions.transfer import _native


# CI experiment: compare the native wheel build for upstream and fork PRs.
class TestExtensionWheel(unittest.TestCase):
    def test_wheel_abi_tags(self):
        wheel_metadata = distribution("azure-storage-extensionstransfer").read_text(
            "WHEEL"
        )
        if wheel_metadata is None:
            self.fail("Installed extension is missing WHEEL metadata")
        tags = [
            line.removeprefix("Tag: ")
            for line in wheel_metadata.splitlines()
            if line.startswith("Tag: ")
        ]
        self.assertTrue(tags, "Installed extension has no wheel tags")
        expected_prefix = (
            "cp314-cp314t-"
            if sysconfig.get_config_var("Py_GIL_DISABLED")
            else "cp311-abi3-"
        )
        for tag in tags:
            with self.subTest(tag=tag):
                self.assertTrue(
                    tag.startswith(expected_prefix),
                    f"Expected a {expected_prefix} wheel, got {tag}",
                )

    def test_native_module_available(self):
        self.assertTrue(transfer.is_available())
        self.assertEqual(
            transfer.__version__, version("azure-storage-extensionstransfer")
        )
        self.assertIs(transfer.NativeTransferError, _native.NativeTransferError)
        self.assertTrue(issubclass(transfer.NativeTransferError, Exception))
        self.assertTrue(callable(transfer.upload_blob))
        self.assertTrue(callable(transfer.download_blob))
        self.assertTrue(callable(_native.upload_blob))
        self.assertTrue(callable(_native.download_blob))
        self.assertIsInstance(_native.NativeDownloadStream, type)


if __name__ == "__main__":
    unittest.main(verbosity=2)
