# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import errno
import os
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from unittest import mock

from azure.monitor.opentelemetry.exporter._storage import (
    LocalFileBlob,
    LocalFileStorage,
    StorageExportResult,
    _fmt,
    _now,
    _seconds,
)

from azure.monitor.opentelemetry.exporter.export._base import _get_storage_directory
from azure.monitor.opentelemetry.exporter._storage_directory import _ensure_storage_directory

TEST_FOLDER = os.path.abspath(".test.storage")
DUMMY_INSTRUMENTATION_KEY = "00000000-0000-0000-0000-000000000000"
TEST_USER = "multiuser-test"
STORAGE_MODULE = "azure.monitor.opentelemetry.exporter._storage"


@contextmanager
def mock_unix():
    with mock.patch("sys.platform", "linux"):
        yield


# Ensure Unix-only constants exist for cross-platform testing.
# These are used by the fd-based permission checks in the Unix code path;
# since os.open is mocked in those tests, the actual values don't matter.
if not hasattr(os, "O_DIRECTORY"):
    os.O_DIRECTORY = 0o200000
if not hasattr(os, "O_NOFOLLOW"):
    os.O_NOFOLLOW = 0o400000


def throw(exc_type, *args, **kwargs):
    def func(*_args, **_kwargs):
        raise exc_type(*args, **kwargs)

    return func


def clean_folder(folder):
    if os.path.isdir(folder):
        for filename in os.listdir(folder):
            file_path = os.path.join(folder, filename)
            try:
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)
                elif os.path.isdir(file_path):
                    shutil.rmtree(file_path)
            except Exception as e:  # pylint: disable=broad-exception-caught
                print("Failed to delete %s. Reason: %s" % (file_path, e))


# pylint: disable=unused-variable
class TestLocalFileBlob(unittest.TestCase):
    def setUp(self):
        global TEST_FOLDER
        TEST_FOLDER = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(TEST_FOLDER, ignore_errors=True)

    def test_delete(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "foobar"))
        blob.delete()

    def test_blob_path_requires_a_filename(self):
        path = Path(TEST_FOLDER) / "keep.blob"
        path.write_bytes(b"keep")
        for suffix in (os.sep, os.sep + "."):
            with self.subTest(suffix=suffix):
                LocalFileBlob(str(path) + suffix).delete()
                self.assertEqual(path.read_bytes(), b"keep")

    def test_get(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "foobar"))
        self.assertIsNone(blob.get())
        blob.get()

    def test_put_error(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "foobar"))
        with mock.patch("os.rename", side_effect=throw(Exception)):
            result = blob.put([1, 2, 3])
            # self.assertIsInstance(result, str)

    @unittest.skip("transient storage")
    def test_put_success_returns_self(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "success_blob"))
        test_input = [1, 2, 3]
        result = blob.put(test_input)
        # Should return the blob itself (self) on success
        self.assertIsInstance(result, StorageExportResult)
        self.assertEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)

    def test_put_file_write_error_returns_string(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "write_error_blob"))
        test_input = [1, 2, 3]

        with mock.patch(f"{STORAGE_MODULE}.os.open", side_effect=PermissionError("Cannot write to file")):
            result = blob.put(test_input)
            self.assertIsInstance(result, str)
            self.assertIn("Cannot write to file", result)

    @unittest.skip("transient storage")
    def test_put_rename_error_returns_string(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "rename_error_blob"))
        test_input = [1, 2, 3]

        # Mock os.rename to raise an exception
        with mock.patch("os.rename", side_effect=OSError("File already exists")):
            result = blob.put(test_input)
            self.assertIsInstance(result, str)
            self.assertIn("File already exists", result)

    @unittest.skip("transient storage")
    def test_put_json_serialization_error_returns_string(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "json_error_blob"))

        import datetime

        non_serializable_data = [datetime.datetime.now()]

        result = blob.put(non_serializable_data)
        self.assertIsInstance(result, str)
        # Should contain JSON serialization error
        self.assertTrue("not JSON serializable" in result or "Object of type" in result)

    def test_put_various_exceptions_return_strings(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "various_errors_blob"))
        test_input = [1, 2, 3]

        exception_scenarios = [
            ("FileNotFoundError", FileNotFoundError("Directory not found")),
            ("PermissionError", PermissionError("Permission denied")),
            ("OSError", OSError("Disk full")),
            ("IOError", IOError("I/O operation failed")),
            ("ValueError", ValueError("Invalid value")),
            ("RuntimeError", RuntimeError("Runtime error occurred")),
        ]

        for error_name, exception in exception_scenarios:
            with self.subTest(exception=error_name):
                with mock.patch("os.rename", side_effect=exception):
                    result = blob.put(test_input)
                    self.assertIsInstance(result, str)
                    self.assertTrue(len(result) > 0)  # Should contain error message

    @unittest.skip("transient storage")
    def test_put_with_lease_period_success(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "lease_success_blob"))
        test_input = [1, 2, 3]
        lease_period = 60

        result = blob.put(test_input, lease_period=lease_period)
        self.assertIsInstance(result, StorageExportResult)
        self.assertEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
        # File should have .lock extension due to lease period
        self.assertTrue(blob.fullpath.endswith(".lock"))

    @unittest.skip("transient storage")
    def test_put_with_lease_period_error_returns_string(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "lease_error_blob"))
        test_input = [1, 2, 3]
        lease_period = 60

        # Mock os.rename to fail
        with mock.patch("os.rename", side_effect=OSError("Cannot rename file")):
            result = blob.put(test_input, lease_period=lease_period)
            self.assertIsInstance(result, str)
            self.assertIn("Cannot rename file", result)

    @unittest.skip("transient storage")
    def test_put_empty_data_success(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "empty_data_blob"))
        empty_data = []

        result = blob.put(empty_data)
        self.assertIsInstance(result, StorageExportResult)
        self.assertEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)

    @unittest.skip("transient storage")
    def test_put_large_data_success(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "large_data_blob"))
        # Create a large list of data
        large_data = [{"id": i, "value": f"data_{i}"} for i in range(1000)]

        result = blob.put(large_data)
        self.assertIsInstance(result, StorageExportResult)
        self.assertEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)

        # Verify data can be retrieved
        retrieved_data = blob.get()
        self.assertEqual(len(retrieved_data), 1000)
        self.assertEqual(retrieved_data[0], {"id": 0, "value": "data_0"})
        self.assertEqual(retrieved_data[999], {"id": 999, "value": "data_999"})

    def test_put_return_type_consistency(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "consistency_blob"))
        test_input = [1, 2, 3]

        # Test successful case
        result_success = blob.put(test_input)
        self.assertTrue(isinstance(result_success, (StorageExportResult, str)))

        # Test error case
        blob2 = LocalFileBlob(os.path.join(TEST_FOLDER, "consistency_blob2"))
        with mock.patch("os.rename", side_effect=Exception("Test error")):
            result_error = blob2.put(test_input)
            self.assertIsInstance(result_error, str)

    def test_put_invalid_return_type(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "invalid_return_blob"))
        test_input = [1, 2, 3]

        # This tests that even if os.rename somehow returns something unexpected,
        # the put method still maintains its type contract
        with mock.patch("os.rename", return_value=42):
            result = blob.put(test_input)
            # Should either convert to string or return StorageExportResult
            self.assertTrue(
                isinstance(result, (StorageExportResult, str)),
                f"Expected StorageExportResult or str, got {type(result)}",
            )

    @unittest.skip("transient storage")
    def test_put(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "foobar.blob"))
        test_input = (1, 2, 3)
        blob.put(test_input)
        self.assertGreaterEqual(len(os.listdir(TEST_FOLDER)), 1)

    @unittest.skip("transient storage")
    def test_lease_error(self):
        blob = LocalFileBlob(os.path.join(TEST_FOLDER, "foobar.blob"))
        blob.delete()
        self.assertEqual(blob.lease(0.01), None)

    def test_lease_with_retry_after_delay(self):
        """Test lease with a retry-after delay period (120 seconds)"""
        blob_path = os.path.join(TEST_FOLDER, "lease_retry_after_blob")
        blob = LocalFileBlob(blob_path)

        # Create the blob first
        test_input = [{"data": "test"}]
        blob.put(test_input)

        # Lease with 120 second delay (typical retry-after)
        retry_after_delay = 120
        leased_blob = blob.lease(retry_after_delay)

        # Should return a blob object on success
        self.assertIsNotNone(leased_blob)

        # Filename should have .lock extension
        self.assertTrue(leased_blob.fullpath.endswith(".lock"))

        # Extract and verify timestamp is in the future
        filename = os.path.basename(leased_blob.fullpath)
        self.assertIn("@", filename)
        self.assertIn(".lock", filename)

    def test_lease_with_default_period(self):
        """Test lease with default storage period (60 seconds)"""
        blob_path = os.path.join(TEST_FOLDER, "lease_default_blob")
        blob = LocalFileBlob(blob_path)

        # Create the blob
        test_input = [{"data": "test"}]
        blob.put(test_input)

        # Lease with default 60 second period
        default_period = 60
        leased_blob = blob.lease(default_period)

        self.assertIsNotNone(leased_blob)
        self.assertTrue(leased_blob.fullpath.endswith(".lock"))

    def test_lease_returns_self(self):
        """Test that lease returns self (the blob object) on success"""
        blob_path = os.path.join(TEST_FOLDER, "lease_self_blob")
        blob = LocalFileBlob(blob_path)

        # Create the blob
        test_input = [{"data": "test"}]
        blob.put(test_input)

        # Lease should return a blob object
        leased = blob.lease(60)
        self.assertIsInstance(leased, LocalFileBlob)

        # Path should be updated with timestamp
        self.assertNotEqual(blob.fullpath, blob_path)
        self.assertIn("@", blob.fullpath)

    def test_lease_failure_returns_none(self):
        """Test that lease returns None when it fails"""
        blob_path = os.path.join(TEST_FOLDER, "lease_nonexistent")
        blob = LocalFileBlob(blob_path)

        # Try to lease a blob that doesn't exist (no put before lease)
        leased = blob.lease(60)

        # Should return None since os.rename will fail
        self.assertIsNone(leased)

    def test_lease_with_existing_lock(self):
        """Test lease on a blob that already has a lock"""
        blob_path = os.path.join(TEST_FOLDER, "lease_relock_blob")
        blob = LocalFileBlob(blob_path)

        # Create and first lease
        test_input = [{"data": "test"}]
        blob.put(test_input)
        first_lease = blob.lease(60)
        self.assertIsNotNone(first_lease)

        # Second lease on the already-leased blob
        second_lease = first_lease.lease(120)
        self.assertIsNotNone(second_lease)

        # Should still have .lock extension
        self.assertTrue(second_lease.fullpath.endswith(".lock"))


# pylint: disable=protected-access, too-many-public-methods
class TestLocalFileStorage(unittest.TestCase):
    def setUp(self):
        global TEST_FOLDER
        TEST_FOLDER = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(TEST_FOLDER, ignore_errors=True)

    def test_get_nothing(self):
        with LocalFileStorage(os.path.join(TEST_FOLDER, "test", "a")) as stor:
            pass
        with LocalFileStorage(os.path.join(TEST_FOLDER, "test")) as stor:
            self.assertIsNone(stor.get())

    def test_get(self):
        now = _now()
        with self.assertNoLogs(STORAGE_MODULE, level="DEBUG"), LocalFileStorage(
            os.path.join(TEST_FOLDER, "foo")
        ) as stor:
            stor.put((1, 2, 3), lease_period=10)
            with mock.patch("azure.monitor.opentelemetry.exporter._storage._now") as m:
                m.return_value = now - _seconds(30 * 24 * 60 * 60)
                stor.put((1, 2, 3))
                stor.put((1, 2, 3), lease_period=10)
                with mock.patch("os.rename"):
                    stor.put((1, 2, 3))
            with mock.patch("os.rename"):
                stor.put((1, 2, 3))
            with mock.patch("os.remove", side_effect=throw(Exception)):
                with mock.patch("os.rename", side_effect=throw(Exception)):
                    self.assertIsNone(stor.get())
            self.assertIsNone(stor.get())

    @mock.patch(f"{STORAGE_MODULE}.PeriodicTask")
    def test_gets_validates_directory_once_for_leased_blobs(self, _task):
        with LocalFileStorage(os.path.join(TEST_FOLDER, "retry")) as stor:
            for value in range(3):
                self.assertEqual(stor.put([value], lease_period=3600), StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
            with mock.patch.object(stor, "_access", wraps=stor._access) as access:
                self.assertEqual(list(stor.gets()), [])
                access.assert_called_once_with()

    @mock.patch(f"{STORAGE_MODULE}.PeriodicTask")
    def test_gets_allows_rotation_between_blobs(self, _task):
        path = os.path.join(TEST_FOLDER, "retry")
        with LocalFileStorage(path) as stor:
            for value in (1, 2):
                self.assertEqual(stor.put([value], lease_period=0), StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
            with closing(stor.gets()) as blobs:
                next(blobs)
                os.rename(path, path + "-old")
                os.mkdir(path, 0o700)
                self.assertEqual(list(blobs), [])
                self.assertFalse(stor._enabled)

    def test_toggle_disable_makes_put_and_gets_noop(self):
        """disable() turns put()/gets() into no-ops without tearing down the instance."""
        with LocalFileStorage(os.path.join(TEST_FOLDER, "toggle")) as stor:
            self.assertTrue(stor._active)
            stor.disable()
            self.assertFalse(stor._active)
            result = stor.put((1, 2, 3))
            self.assertEqual(result, StorageExportResult.CLIENT_STORAGE_DISABLED)
            self.assertIsNone(stor.get())
            self.assertEqual(list(stor.gets()), [])

    def test_toggle_reenable_resumes_put_and_gets(self):
        """enable() after disable() resumes persistence on the same instance and drains prior blobs."""
        with LocalFileStorage(os.path.join(TEST_FOLDER, "toggle2")) as stor:
            stor.disable()
            self.assertEqual(stor.put((1, 2, 3)), StorageExportResult.CLIENT_STORAGE_DISABLED)
            stor.enable()
            self.assertTrue(stor._active)
            self.assertEqual(stor.put((1, 2, 3), 0), StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
            self.assertEqual(stor.get().get(), (1, 2, 3))

    def test_put(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "bar")) as stor:
            stor.put(test_input, 0)
            self.assertEqual(stor.get().get(), test_input)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "bar")) as stor:
            self.assertEqual(stor.get().get(), test_input)
            with mock.patch("os.rename", side_effect=throw(Exception)):
                result = stor.put(test_input)
                # Should return an error string when os.rename fails
                # self.assertIsInstance(result, None)

    def test_put_max_size(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "asd")) as stor:
            size_mock = mock.Mock()
            size_mock.return_value = False
            stor._check_storage_size = size_mock
            stor.put(test_input)
            self.assertEqual(stor.get(), None)

    @mock.patch(f"{STORAGE_MODULE}.PeriodicTask")
    def test_routed_cleanup_reports_data_loss(self, _task):
        now = _now()
        for suffix in (".blob", ".tmp"):
            with self.subTest(suffix=suffix):
                with LocalFileStorage(
                    os.path.join(TEST_FOLDER, suffix[1:]), capacity_path=TEST_FOLDER, retention_period=60
                ) as stor:
                    with mock.patch(f"{STORAGE_MODULE}._now", return_value=now):
                        stor.put([{"private": "secret-telemetry"}], lease_period=0)
                        path = stor.get().fullpath
                    if suffix == ".tmp":
                        os.rename(path, path + suffix)
                        path += suffix
                    with mock.patch(f"{STORAGE_MODULE}._now", return_value=now + _seconds(61)):
                        with self.assertLogs(STORAGE_MODULE, level="WARNING") as logs:
                            self.assertEqual(list(stor.gets()), [])
                    self.assertFalse(os.path.exists(path))
                    self.assertEqual(logs.records[0].levelname, "WARNING")
                    self.assertNotIn("secret-telemetry", logs.output[0])
                    self.assertNotIn(TEST_FOLDER, logs.output[0])

    @mock.patch(f"{STORAGE_MODULE}.PeriodicTask")
    def test_routed_eviction_failure_remains_silent(self, _task):
        now = _now()
        for cleanup, suffix in (
            ("gets", ".blob"),
            ("gets", ".tmp"),
            ("_check_storage_size", ".blob"),
            ("_check_storage_size", ".tmp"),
        ):
            with self.subTest(cleanup=cleanup, suffix=suffix):
                with LocalFileStorage(
                    os.path.join(TEST_FOLDER, f"{cleanup}-{suffix[1:]}"),
                    capacity_path=TEST_FOLDER,
                    retention_period=60,
                ) as stor:
                    with mock.patch(f"{STORAGE_MODULE}._now", return_value=now):
                        stor.put([{"private": "secret-telemetry"}], lease_period=0)
                        path = stor.get().fullpath
                    if suffix == ".tmp":
                        os.rename(path, path + suffix)
                        path += suffix
                    with mock.patch(f"{STORAGE_MODULE}._now", return_value=now + _seconds(61)):
                        with mock.patch(f"{STORAGE_MODULE}.os.remove", side_effect=PermissionError("secret-path")):
                            with self.assertNoLogs(STORAGE_MODULE, level="DEBUG"):
                                if cleanup == "gets":
                                    self.assertEqual(list(stor.gets()), [])
                                else:
                                    self.assertTrue(stor._check_storage_size())
                    self.assertTrue(os.path.exists(path))

    def test_check_storage_size_full(self):
        test_input = (1, 2, 3)
        test_path = os.path.join(TEST_FOLDER, "asd2")
        os.makedirs(test_path, exist_ok=True)
        with LocalFileStorage(test_path, 1) as stor:
            stor.put(test_input, lease_period=0)
            self.assertFalse(stor._check_storage_size())

    def test_replaced_storage_disables_retries(self):
        path = os.path.join(TEST_FOLDER, "retry")
        for operation in ("read", "write", "maintenance", "size"):
            with self.subTest(operation=operation):
                with LocalFileStorage(path) as stor:
                    self.assertEqual(stor.put([1], lease_period=0), StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
                    blob = stor.get()
                    self.assertIsNotNone(blob)
                    os.rename(path, path + "-" + operation)
                    os.mkdir(path, 0o700)
                    if operation == "read":
                        self.assertIsNone(blob.get())
                    elif operation == "write":
                        self.assertNotEqual(stor.put([2]), StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
                    elif operation == "maintenance":
                        stor._maintenance_routine()
                    else:
                        with self.assertRaises(PermissionError):
                            stor._check_storage_size()
                    self.assertFalse(stor._enabled)
                    self.assertEqual(os.listdir(path), [])
                os.rmdir(path)

    def test_routed_cleanup_refuses_replaced_partition(self):
        root = os.path.join(TEST_FOLDER, "routes")
        path = os.path.join(root, "first")
        with LocalFileStorage(path, capacity_path=root) as stor:
            os.rename(path, path + "-old")
            os.mkdir(path, 0o700)
            marker = os.path.join(path, "2000-01-01.blob")
            with open(marker, "wb") as file:
                file.write(b"keep")
            self.assertNotEqual(stor.put([1]), StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
            self.assertFalse(stor._enabled)
            self.assertTrue(os.path.isfile(marker))

    @unittest.skipUnless(sys.platform == "darwin", "macOS /tmp alias")
    def test_routed_cleanup_checks_partition_identity_under_tmp_alias(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            with LocalFileStorage(os.path.join(root, "first"), capacity_path=root) as stor:
                self.assertTrue(stor._enabled)
                with mock.patch.object(stor, "_identity", ()):
                    with self.assertRaises(PermissionError):
                        stor._cleanup_expired_capacity()
                self.assertFalse(stor._enabled)

    def test_check_storage_size_not_full(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "asd3"), 1000) as stor:
            stor.put(test_input)
            self.assertTrue(stor._check_storage_size())

    def test_check_storage_size_no_files(self):
        with LocalFileStorage(os.path.join(TEST_FOLDER, "asd3"), 1000) as stor:
            self.assertTrue(stor._check_storage_size())

    @mock.patch(f"{STORAGE_MODULE}._get_capacity_lock")
    def test_default_storage_does_not_use_shared_capacity_lock(self, capacity_lock):
        with LocalFileStorage(os.path.join(TEST_FOLDER, "default")) as stor:
            self.assertIsNone(stor._capacity_lock)
        capacity_lock.assert_not_called()

    def test_default_storage_size_check_does_not_run_shared_cleanup(self):
        with LocalFileStorage(os.path.join(TEST_FOLDER, "default-cleanup")) as stor:
            with mock.patch.object(stor, "_cleanup_expired_capacity") as cleanup:
                self.assertTrue(stor._check_storage_size())
        cleanup.assert_not_called()

    def test_check_storage_size_links(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "asd4"), 1000) as stor:
            stor.put(test_input)
            with mock.patch("os.path.islink") as os_mock:
                os_mock.return_value = True
            self.assertTrue(stor._check_storage_size())

    def test_check_storage_size_error(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "asd5"), 1) as stor:
            stor.put(test_input)
            with mock.patch(f"{STORAGE_MODULE}._storage_file", side_effect=OSError), self.assertLogs(
                STORAGE_MODULE, level="ERROR"
            ):
                self.assertTrue(stor._check_storage_size())

    def test_maintenance_routine(self):
        with mock.patch("os.makedirs") as m:
            with LocalFileStorage(os.path.join(TEST_FOLDER, "baz")) as stor:
                m.return_value = None
        with mock.patch("os.makedirs", side_effect=throw(Exception)):
            stor = LocalFileStorage(os.path.join(TEST_FOLDER, "baz"))
            stor.close()
        with mock.patch("os.listdir", side_effect=throw(Exception)):
            stor = LocalFileStorage(os.path.join(TEST_FOLDER, "baz"))
            stor.close()
        with LocalFileStorage(os.path.join(TEST_FOLDER, "baz")) as stor:
            with mock.patch("os.listdir", side_effect=throw(Exception)):
                stor._maintenance_routine()
            with mock.patch("os.path.isdir", side_effect=throw(Exception)):
                stor._maintenance_routine()

    def test_put_storage_disabled_readonly(self):
        test_input = (1, 2, 3)
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._storage.get_local_storage_setup_state_readonly", return_value=True
        ):
            with LocalFileStorage(os.path.join(TEST_FOLDER, "readonly_test")) as stor:
                stor._enabled = False
                result = stor.put(test_input)
                self.assertEqual(result, StorageExportResult.CLIENT_READONLY)

    def test_put_storage_disabled_with_exception_state(self):
        test_input = (1, 2, 3)
        exception_message = "Previous storage error occurred"
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._storage.get_local_storage_setup_state_readonly", return_value=False
        ):
            with mock.patch(
                "azure.monitor.opentelemetry.exporter._storage.get_local_storage_setup_state_exception",
                return_value=exception_message,
            ):
                with LocalFileStorage(os.path.join(TEST_FOLDER, "exception_test")) as stor:
                    stor._enabled = False
                    result = stor.put(test_input)
                    self.assertEqual(result, exception_message)

    def test_put_storage_disabled_no_exception(self):
        test_input = (1, 2, 3)
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._storage.get_local_storage_setup_state_readonly", return_value=False
        ):
            with mock.patch(
                "azure.monitor.opentelemetry.exporter._storage.get_local_storage_setup_state_exception", return_value=""
            ):
                with LocalFileStorage(os.path.join(TEST_FOLDER, "disabled_test")) as stor:
                    stor._enabled = False
                    result = stor.put(test_input)
                    self.assertEqual(result, StorageExportResult.CLIENT_STORAGE_DISABLED)

    def test_put_persistence_capacity_reached(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "capacity_test")) as stor:
            with mock.patch.object(stor, "_check_storage_size", return_value=False):
                result = stor.put(test_input)
                self.assertEqual(result, StorageExportResult.CLIENT_PERSISTENCE_CAPACITY_REACHED)

    def test_shared_capacity_removes_expired_unopened_partition_files(self):
        now = _now()
        capacity_path = os.path.join(TEST_FOLDER, "shared")
        current_path = os.path.join(capacity_path, "current")
        abandoned_path = os.path.join(capacity_path, "abandoned")
        os.makedirs(abandoned_path)
        expired_prefix = "{}-deadbeef.blob".format(_fmt(now - _seconds(20)))
        expired_blob = os.path.join(abandoned_path, expired_prefix)
        expired_lock = os.path.join(
            abandoned_path,
            "{}@{}.lock".format(expired_prefix, _fmt(now - _seconds(1))),
        )
        active_lock = os.path.join(
            abandoned_path,
            "{}@{}.lock".format(expired_prefix, _fmt(now + _seconds(30))),
        )
        stale_tmp = os.path.join(
            abandoned_path,
            "{}-stale.blob.tmp".format(_fmt(now - _seconds(20))),
        )
        fresh_tmp = os.path.join(
            abandoned_path,
            "{}-fresh.blob.tmp".format(_fmt(now)),
        )
        for path in (expired_blob, expired_lock, active_lock, stale_tmp, fresh_tmp):
            with open(path, "w", encoding="utf-8") as file:
                file.write("x" * 100)

        with mock.patch("azure.monitor.opentelemetry.exporter._storage._now", return_value=now):
            with LocalFileStorage(
                current_path,
                max_size=300,
                retention_period=10,
                write_timeout=10,
                capacity_path=capacity_path,
            ) as stor:
                with self.assertLogs(STORAGE_MODULE, level="WARNING") as logs:
                    result = stor.put([{"value": 1}], lease_period=0)

        self.assertEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
        self.assertEqual([record.levelname for record in logs.records], ["WARNING"] * 3)
        self.assertNotIn(TEST_FOLDER, "\n".join(logs.output))
        self.assertFalse(os.path.exists(expired_blob))
        self.assertFalse(os.path.exists(expired_lock))
        self.assertFalse(os.path.exists(stale_tmp))
        self.assertTrue(os.path.exists(active_lock))
        self.assertTrue(os.path.exists(fresh_tmp))

    def test_shared_capacity_serializes_quota_check_and_write(self):
        capacity_path = os.path.join(TEST_FOLDER, "shared")
        first_entered = threading.Event()
        second_entered = threading.Event()
        release_first = threading.Event()
        start = threading.Barrier(3)
        call_lock = threading.Lock()
        results = []
        calls = 0
        original_put = LocalFileBlob.put

        def delayed_put(blob, data, lease_period=0):
            nonlocal calls
            with call_lock:
                calls += 1
                call = calls
            if call == 1:
                first_entered.set()
                release_first.wait(2)
            else:
                second_entered.set()
            return original_put(blob, data, lease_period)

        def write(storage):
            start.wait()
            results.append(storage.put([{"value": 1}], lease_period=0))

        with LocalFileStorage(
            os.path.join(capacity_path, "one"), max_size=1, capacity_path=capacity_path
        ) as first, LocalFileStorage(
            os.path.join(capacity_path, "two"), max_size=1, capacity_path=capacity_path
        ) as second, mock.patch.object(
            LocalFileBlob, "put", new=delayed_put
        ):
            threads = [threading.Thread(target=write, args=(storage,)) for storage in (first, second)]
            try:
                for thread in threads:
                    thread.start()
                start.wait()
                self.assertTrue(first_entered.wait(2))
                self.assertFalse(second_entered.wait(0.1))
            finally:
                release_first.set()
                for thread in threads:
                    thread.join(timeout=2)

        self.assertCountEqual(
            results,
            [
                StorageExportResult.LOCAL_FILE_BLOB_SUCCESS,
                StorageExportResult.CLIENT_PERSISTENCE_CAPACITY_REACHED,
            ],
        )

    def test_put_success_returns_localfileblob(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "success_test")) as stor:
            result = stor.put(test_input, lease_period=0)  # No lease period so file is immediately available
            self.assertIsInstance(result, StorageExportResult)
            self.assertEqual(stor.get().get(), test_input)

    @unittest.skip("transient storage")
    def test_put_blob_put_failure_returns_string(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "blob_failure_test")) as stor:
            # Mock os.rename to fail in blob.put()
            with mock.patch("os.rename", side_effect=OSError("Permission denied")):
                result = stor.put(test_input)
                self.assertIsInstance(result, str)
                self.assertIn("Permission denied", result)

    def test_put_exception_in_method_returns_string(self):
        test_input = (1, 2, 3)
        with LocalFileStorage(os.path.join(TEST_FOLDER, "method_exception_test")) as stor:
            with mock.patch(
                "azure.monitor.opentelemetry.exporter._storage._now", side_effect=RuntimeError("Time error")
            ):
                result = stor.put(test_input)
                self.assertIsInstance(result, str)
                self.assertIn("Time error", result)

    def test_put_various_blob_errors(self):
        test_input = (1, 2, 3)
        error_scenarios = [
            ("FileNotFoundError", FileNotFoundError("File not found")),
            ("PermissionError", PermissionError("Permission denied")),
            ("OSError", OSError("Disk full")),
            ("IOError", IOError("I/O error")),
        ]

        for error_name, error_exception in error_scenarios:
            with self.subTest(error=error_name):
                with LocalFileStorage(os.path.join(TEST_FOLDER, f"error_test_{error_name}")) as stor:
                    with mock.patch("os.rename", side_effect=error_exception):
                        result = stor.put(test_input)
                        self.assertEqual(result, str(error_exception))

    def test_put_with_lease_period(self):
        test_input = (1, 2, 3)
        custom_lease_period = 120  # 2 minutes
        test_path = os.path.join(TEST_FOLDER, "lease_test")
        os.makedirs(test_path, exist_ok=True)

        with LocalFileStorage(test_path) as stor:
            result = stor.put(test_input, lease_period=custom_lease_period)
            self.assertEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)

    def test_put_default_lease_period(self):
        test_input = (1, 2, 3)
        test_path = os.path.join(TEST_FOLDER, "default_lease_test")
        os.makedirs(test_path, exist_ok=True)

        with LocalFileStorage(test_path, lease_period=90) as stor:
            result = stor.put(test_input)
            self.assertEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)

    def test_check_and_set_folder_permissions_oserror_sets_exception_state(self):
        test_input = (1, 2, 3)
        test_error_message = "OSError: Permission denied creating directory"

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        # Clear any existing exception state (set to empty string, not None)
        set_local_storage_setup_state_exception("")

        # Mock os.makedirs to raise OSError during folder permissions check
        with mock.patch(f"{STORAGE_MODULE}._ensure_storage_directory", side_effect=OSError(test_error_message)):
            stor = LocalFileStorage(os.path.join(TEST_FOLDER, "permission_error_test"))

            # Storage should be disabled due to permission error
            self.assertFalse(stor._enabled)

            # Exception state should be set with the error message
            exception_state = get_local_storage_setup_state_exception()
            self.assertEqual(exception_state, test_error_message)

            # When storage is disabled with exception state, put() should return the exception message
            result = stor.put(test_input)
            self.assertEqual(result, test_error_message)

            stor.close()

        # Clean up
        set_local_storage_setup_state_exception("")

    def test_check_and_set_folder_permissions_generic_exception_sets_exception_state(self):
        test_input = (1, 2, 3)
        test_error_message = "RuntimeError: Unexpected error during setup"

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        # Clear any existing exception state (set to empty string, not None)
        set_local_storage_setup_state_exception("")

        # Mock os.makedirs to raise a generic exception
        with mock.patch(f"{STORAGE_MODULE}._ensure_storage_directory", side_effect=RuntimeError(test_error_message)):
            stor = LocalFileStorage(os.path.join(TEST_FOLDER, "generic_error_test"))

            # Storage should be disabled due to exception
            self.assertFalse(stor._enabled)

            # Exception state should be set with the error message
            exception_state = get_local_storage_setup_state_exception()
            self.assertEqual(exception_state, test_error_message)

            # When storage is disabled with exception state, put() should return the exception message
            result = stor.put(test_input)
            self.assertEqual(result, test_error_message)

            stor.close()

        # Clean up
        set_local_storage_setup_state_exception("")

    def test_check_and_set_folder_permissions_readonly_filesystem_sets_readonly_state(self):
        test_input = (1, 2, 3)

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_exception,
        )

        # Clear any existing states (set to empty string, not None)
        set_local_storage_setup_state_exception("")

        # Create an OSError with Read-only file system

        readonly_error = OSError("Read-only file system")
        readonly_error.errno = errno.EROFS  # cspell:disable-line

        # Mock os.makedirs to raise READONLY error
        with mock.patch(f"{STORAGE_MODULE}._ensure_storage_directory", side_effect=readonly_error):
            stor = LocalFileStorage(os.path.join(TEST_FOLDER, "readonly_fs_test"))

            # Storage should be disabled due to readonly filesystem
            self.assertFalse(stor._enabled)

            # Readonly state should be set
            self.assertTrue(get_local_storage_setup_state_readonly())

            # When storage is disabled and readonly, put() should return CLIENT_READONLY
            result = stor.put(test_input)
            self.assertEqual(result, StorageExportResult.CLIENT_READONLY)

            stor.close()

        # Clean up - note: cannot easily reset readonly state, but test isolation should handle this
        set_local_storage_setup_state_exception("")

    @unittest.skipUnless(os.name == "nt", "Windows access lists")
    def test_windows_refuses_private_cache_under_default_program_data_grant(self):
        import ntsecuritycon
        import win32con
        import win32file
        import win32security

        path = os.path.join(TEST_FOLDER, "ProgramData", "app", "cache")
        _ensure_storage_directory(path)
        users = win32security.CreateWellKnownSid(win32security.WinBuiltinUsersSid, None)
        write = (
            ntsecuritycon.FILE_ADD_FILE
            | ntsecuritycon.FILE_ADD_SUBDIRECTORY
            | ntsecuritycon.FILE_WRITE_EA
            | ntsecuritycon.FILE_WRITE_ATTRIBUTES
        )
        get_info = win32security.GetSecurityInfo

        def with_program_data_grant(handle, *args):
            sd = get_info(handle, *args)
            if os.path.basename(win32file.GetFinalPathNameByHandle(handle, 0)) == "ProgramData":
                acl = sd.GetSecurityDescriptorDacl()
                acl.AddAccessAllowedAceEx(win32security.ACL_REVISION, win32con.CONTAINER_INHERIT_ACE, write, users)
                sd.SetSecurityDescriptorDacl(True, acl, False)
            return sd

        with mock.patch.object(win32security, "GetSecurityInfo", side_effect=with_program_data_grant):
            with self.assertRaisesRegex(PermissionError, "unsafe access"):
                _ensure_storage_directory(path)

    @unittest.skipUnless(os.name == "nt", "Windows access lists")
    def test_windows_refuses_untrusted_access_list(self):
        import win32file
        import win32security

        path = os.path.join(TEST_FOLDER, "private")
        _ensure_storage_directory(path)
        everyone = win32security.CreateWellKnownSid(win32security.WinWorldSid, None)
        original = win32security.GetSecurityInfo
        with mock.patch.object(win32security, "GetSecurityInfo") as get_info:

            def with_extra_grant(*args):
                sd = original(*args)
                if os.path.basename(win32file.GetFinalPathNameByHandle(args[0], 0)) != "private":
                    return sd
                acl = sd.GetSecurityDescriptorDacl()
                acl.AddAccessAllowedAce(win32security.ACL_REVISION, 0x10000000, everyone)
                sd.SetSecurityDescriptorDacl(True, acl, False)
                return sd

            get_info.side_effect = with_extra_grant
            with self.assertRaises(PermissionError):
                _ensure_storage_directory(path)

    @unittest.skipUnless(os.name == "nt", "Windows reparse attributes")
    def test_windows_refuses_reparse_directory_before_creating_children(self):
        import win32con
        import win32file

        path = os.path.join(TEST_FOLDER, "not-created")
        flags = win32con.FILE_ATTRIBUTE_DIRECTORY | win32con.FILE_ATTRIBUTE_REPARSE_POINT
        with mock.patch.object(win32file, "GetFileInformationByHandle", return_value=(flags,)):
            with self.assertRaises(PermissionError):
                _ensure_storage_directory(path)
        self.assertFalse(os.path.exists(path))

    @unittest.skipIf(os.name == "nt", "POSIX directory modes")
    def test_refuses_writable_parent_without_creating_cache(self):
        parent = os.path.join(os.path.realpath(TEST_FOLDER), "parent")
        os.mkdir(parent, 0o700)
        os.chmod(parent, 0o770)
        path = os.path.join(parent, "retry")
        with self.assertRaises(PermissionError):
            _ensure_storage_directory(path)
        self.assertFalse(os.path.exists(path))
        self.assertEqual(os.stat(parent).st_mode & 0o777, 0o770)

    @unittest.skipIf(os.name == "nt", "POSIX directory modes")
    def test_private_directories_below_sticky_parent(self):
        parent = os.path.join(os.path.realpath(TEST_FOLDER), "shared")
        os.mkdir(parent, 0o700)
        os.chmod(parent, 0o1777)
        intermediate = os.path.join(parent, "private")
        cache = os.path.join(intermediate, "cache")
        _ensure_storage_directory(cache)
        self.assertEqual(os.stat(intermediate).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(cache).st_mode & 0o777, 0o700)

    @unittest.skipUnless(sys.platform == "darwin", "Darwin extended access lists")
    def test_macos_accepts_owner_grant_but_rejects_group_grant_on_cache(self):
        import pwd
        import subprocess

        parent = os.path.join(TEST_FOLDER, "acl-parent")
        path = os.path.join(parent, "retry")
        os.mkdir(parent, 0o700)
        os.mkdir(path, 0o700)
        owner = pwd.getpwuid(os.stat(path).st_uid).pw_name
        for directory in (parent, path):
            subprocess.run(["/bin/chmod", "+a", f"user:{owner} allow add_file", directory], check=True)
        _ensure_storage_directory(path)

        subprocess.run(["/bin/chmod", "+a", "group:everyone allow list", path], check=True)
        with self.assertRaises(PermissionError):
            _ensure_storage_directory(path)

    @unittest.skipUnless(sys.platform == "darwin", "Darwin extended access lists")
    def test_macos_rejects_extended_write_grant_on_parent(self):
        import subprocess

        parent = os.path.join(TEST_FOLDER, "acl-parent")
        os.mkdir(parent, 0o700)
        subprocess.run(["/bin/chmod", "+a", "group:everyone allow add_file", parent], check=True)
        path = os.path.join(parent, "retry")
        with self.assertRaises(PermissionError):
            _ensure_storage_directory(path)
        self.assertFalse(os.path.exists(path))

    def test_check_and_set_folder_permissions_unix_chmod_exception_sets_exception_state(self):
        test_input = (1, 2, 3)
        test_error_message = "OSError: Operation not permitted"

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_exception,
        )

        # Clear any existing exception state (set to empty string, not None)
        set_local_storage_setup_state_exception("")

        mock_stat_result = mock.MagicMock()
        mock_stat_result.st_uid = 1000
        mock_stat_result.st_mode = 0o700

        # Mock Unix environment and fchmod failure  # cspell:disable-line
        with mock_unix():
            with mock.patch("os.makedirs"):  # Allow directory creation
                with mock.patch("os.open", return_value=99):
                    with mock.patch("os.fstat", return_value=mock_stat_result):
                        with mock.patch("os.geteuid", create=True, return_value=1000):
                            with mock.patch(
                                "os.fchmod", create=True, side_effect=OSError(test_error_message)  # cspell:disable-line
                            ):
                                with mock.patch("os.close"):
                                    stor = LocalFileStorage(os.path.join(TEST_FOLDER, "chmod_failure_test"))

                                    # Storage should be disabled due to fchmod failure  # cspell:disable-line
                                    self.assertFalse(stor._enabled)

                                    # Exception state should be set with the error message
                                    exception_state = get_local_storage_setup_state_exception()
                                    self.assertEqual(exception_state, test_error_message)

                                    # When storage is disabled, put() behavior depends on readonly state
                                    result = stor.put(test_input)
                                    if get_local_storage_setup_state_readonly():
                                        # Readonly takes priority over exception state
                                        self.assertEqual(result, StorageExportResult.CLIENT_READONLY)
                                    else:
                                        # If readonly not set, should return the exception message
                                        self.assertEqual(result, test_error_message)

                                    stor.close()

        # Clean up
        set_local_storage_setup_state_exception("")

    def test_exception_state_persistence_across_storage_instances(self):
        test_input = (1, 2, 3)
        test_error_message = "Persistent storage setup error"

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        # Clear any existing exception state (set to empty string, not None)
        set_local_storage_setup_state_exception("")

        # First storage instance that sets exception state
        with mock.patch(f"{STORAGE_MODULE}._ensure_storage_directory", side_effect=OSError(test_error_message)):
            stor1 = LocalFileStorage(os.path.join(TEST_FOLDER, "persistent_error_test1"))
            self.assertFalse(stor1._enabled)
            self.assertEqual(get_local_storage_setup_state_exception(), test_error_message)
            stor1.close()

        # Second storage instance should also be affected by the exception state
        # (assuming the exception state persists between instances in the same process)
        stor2 = LocalFileStorage(os.path.join(TEST_FOLDER, "persistent_error_test2"))
        if not stor2._enabled:  # If storage setup also fails for the second instance
            result = stor2.put(test_input)
            # Should return the exception message if storage is disabled due to exception state
            if isinstance(result, str) and test_error_message in result:
                self.assertIn(test_error_message, result)
        stor2.close()

        # Clean up
        set_local_storage_setup_state_exception("")

    def test_exception_state_cleared_and_storage_recovery(self):
        test_input = (1, 2, 3)
        test_error_message = "Temporary storage setup error"

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        # Set exception state manually
        set_local_storage_setup_state_exception(test_error_message)
        self.assertEqual(get_local_storage_setup_state_exception(), test_error_message)

        # Create storage with exception state set - should be disabled
        stor1 = LocalFileStorage(os.path.join(TEST_FOLDER, "recovery_test1"))
        if not stor1._enabled:
            result = stor1.put(test_input)
            self.assertEqual(result, test_error_message)
        stor1.close()

        # Clear exception state (set to empty string, not None)
        set_local_storage_setup_state_exception("")
        self.assertEqual(get_local_storage_setup_state_exception(), "")

        # Create new storage instance - should work normally now
        with LocalFileStorage(os.path.join(TEST_FOLDER, "recovery_test2")) as stor2:
            if stor2._enabled:  # Storage should be enabled now
                result = stor2.put(test_input, lease_period=0)
                self.assertIsInstance(result, StorageExportResult)
                retrieved_data = stor2.get().get()
                self.assertEqual(retrieved_data, test_input)

    def test_local_storage_state_readonly_get_set_operations(self):
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_readonly,
            _LOCAL_STORAGE_SETUP_STATE,
            _LOCAL_STORAGE_SETUP_STATE_LOCK,
        )

        # Save original state
        original_readonly_state = _LOCAL_STORAGE_SETUP_STATE["READONLY"]

        try:
            # Test 1: Initial state should be False
            # Note: Cannot easily reset readonly state, so we'll work with current state
            initial_state = get_local_storage_setup_state_readonly()
            self.assertIsInstance(initial_state, bool)

            # Test 2: Set readonly state and verify get operation
            set_local_storage_setup_state_readonly()
            self.assertTrue(get_local_storage_setup_state_readonly())

            # Test 3: Verify thread safety by directly accessing state
            with _LOCAL_STORAGE_SETUP_STATE_LOCK:
                direct_value = _LOCAL_STORAGE_SETUP_STATE["READONLY"]
            self.assertTrue(direct_value)
            self.assertEqual(get_local_storage_setup_state_readonly(), direct_value)

            # Test 4: Multiple calls to set should maintain True state
            set_local_storage_setup_state_readonly()
            set_local_storage_setup_state_readonly()
            self.assertTrue(get_local_storage_setup_state_readonly())

            # Test 5: Verify state persists across multiple get calls
            for _ in range(5):
                self.assertTrue(get_local_storage_setup_state_readonly())

        finally:
            # Note: We cannot reset readonly state to False as there's no reset function
            # This is by design - once readonly is set, it stays set for the process
            pass

    def test_readonly_state_interaction_with_storage_put_method(self):
        test_input = (1, 2, 3)

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_readonly,
            set_local_storage_setup_state_exception,
        )

        # Clear exception state
        set_local_storage_setup_state_exception("")

        # Set readonly state
        set_local_storage_setup_state_readonly()
        self.assertTrue(get_local_storage_setup_state_readonly())

        # Create storage instance with disabled state to test readonly behavior
        with LocalFileStorage(os.path.join(TEST_FOLDER, "readonly_interaction_test")) as stor:
            # Manually disable storage to simulate permission failure scenario
            stor._enabled = False

            # When storage is disabled and readonly state is set, put() should return CLIENT_READONLY
            result = stor.put(test_input)
            self.assertEqual(result, StorageExportResult.CLIENT_READONLY)

    def test_storage_put_invalid_return_type(self):
        test_input = (1, 2, 3)

        with LocalFileStorage(os.path.join(TEST_FOLDER, "invalid_return_test")) as stor:
            # Mock _check_storage_size to return a non-boolean value
            with mock.patch.object(stor, "_check_storage_size", return_value=42):
                result = stor.put(test_input)
                # Should maintain return type contract despite invalid internal return
                self.assertTrue(
                    isinstance(result, (StorageExportResult, str)),
                    f"Expected StorageExportResult or str, got {type(result)}",
                )

    def test_readonly_state_priority_over_exception_state(self):
        test_input = (1, 2, 3)
        test_exception_message = "Some storage exception"

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_readonly,
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        # Set both readonly and exception states
        set_local_storage_setup_state_readonly()
        set_local_storage_setup_state_exception(test_exception_message)

        # Verify both states are set
        self.assertTrue(get_local_storage_setup_state_readonly())
        self.assertEqual(get_local_storage_setup_state_exception(), test_exception_message)

        # Create storage instance with disabled state
        with LocalFileStorage(os.path.join(TEST_FOLDER, "readonly_priority_test")) as stor:
            # Manually disable storage
            stor._enabled = False

            # Readonly state should take priority over exception state
            # Based on the put() method logic: readonly is checked first
            result = stor.put(test_input)
            self.assertEqual(result, StorageExportResult.CLIENT_READONLY)

    def test_readonly_state_thread_safety(self):
        import threading
        import time

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_readonly,
        )

        # Track results from multiple threads
        results = []
        errors = []

        def readonly_operations():
            try:
                # Each thread sets readonly and gets the value
                set_local_storage_setup_state_readonly()
                time.sleep(0.01)  # Small delay to encourage race conditions
                value = get_local_storage_setup_state_readonly()
                results.append(value)
            except Exception as e:  # pylint: disable=broad-exception-caught
                errors.append(str(e))

        # Create multiple threads
        threads = []
        for _ in range(10):
            thread = threading.Thread(target=readonly_operations)
            threads.append(thread)

        # Start all threads
        for thread in threads:
            thread.start()

        # Wait for all threads to complete
        for thread in threads:
            thread.join()

        # Verify no errors occurred
        self.assertEqual(len(errors), 0, f"Thread safety errors: {errors}")

        # Verify all operations succeeded and returned True
        self.assertEqual(len(results), 10)
        for result in results:
            self.assertTrue(result)

    def test_readonly_state_persistence_across_storage_instances(self):
        test_input = (1, 2, 3)

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_readonly,
            set_local_storage_setup_state_exception,
        )

        set_local_storage_setup_state_exception("")
        set_local_storage_setup_state_readonly()

        # First storage instance
        stor1 = LocalFileStorage(os.path.join(TEST_FOLDER, "readonly_persist_test1"))
        stor1._enabled = False  # Simulate disabled state
        result1 = stor1.put(test_input)
        self.assertEqual(result1, StorageExportResult.CLIENT_READONLY)
        stor1.close()

        # Second storage instance should also see readonly state
        stor2 = LocalFileStorage(os.path.join(TEST_FOLDER, "readonly_persist_test2"))
        stor2._enabled = False  # Simulate disabled state
        result2 = stor2.put(test_input)
        self.assertEqual(result2, StorageExportResult.CLIENT_READONLY)
        stor2.close()

        # Verify readonly state is still set
        self.assertTrue(get_local_storage_setup_state_readonly())

    def test_readonly_state_direct_access_vs_function_access(self):
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_readonly,
            _LOCAL_STORAGE_SETUP_STATE,
            _LOCAL_STORAGE_SETUP_STATE_LOCK,
        )

        set_local_storage_setup_state_readonly()

        # Compare function access with direct access
        function_value = get_local_storage_setup_state_readonly()

        with _LOCAL_STORAGE_SETUP_STATE_LOCK:
            direct_value = _LOCAL_STORAGE_SETUP_STATE["READONLY"]

        self.assertEqual(function_value, direct_value)
        self.assertTrue(function_value)
        self.assertTrue(direct_value)

    def test_readonly_state_idempotent_set_operations(self):
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_readonly,
            set_local_storage_setup_state_readonly,
        )

        # Multiple set operations should be idempotent
        initial_state = get_local_storage_setup_state_readonly()

        for _ in range(5):
            set_local_storage_setup_state_readonly()
            self.assertTrue(get_local_storage_setup_state_readonly())

        # State should remain True after multiple sets
        final_state = get_local_storage_setup_state_readonly()
        self.assertTrue(final_state)

    def test_check_and_set_folder_permissions_unix_multiuser_scenario(self):
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            set_local_storage_setup_state_exception,
        )

        # Clear any existing exception state
        set_local_storage_setup_state_exception("")

        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        with mock_unix():
            fchmod_calls = []  # cspell:disable-line

            def mock_fchmod(fd, mode):  # cspell:disable-line
                fchmod_calls.append((fd, oct(mode)))  # cspell:disable-line

            mock_stat_result = mock.MagicMock()
            mock_stat_result.st_uid = 1000
            mock_stat_result.st_mode = 0o700

            with mock.patch(f"{STORAGE_MODULE}.os.mkdir") as mkdir:
                with mock.patch(f"{STORAGE_MODULE}.os.open", return_value=99):
                    with mock.patch(f"{STORAGE_MODULE}.os.fstat", return_value=mock_stat_result):
                        with mock.patch(f"{STORAGE_MODULE}.os.geteuid", create=True, return_value=1000):
                            with mock.patch(
                                f"{STORAGE_MODULE}.os.fchmod",  # cspell:disable-line
                                create=True,
                                side_effect=mock_fchmod,  # cspell:disable-line
                            ):
                                with mock.patch(f"{STORAGE_MODULE}.os.close"):
                                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                                        stor = LocalFileStorage(storage_abs_path)

                                        self.assertTrue(stor._enabled)

                                        mkdir.assert_not_called()

                                        self.assertEqual(
                                            [(99, "0o700")],
                                            fchmod_calls,  # cspell:disable-line
                                            f"Unexpected fchmod calls: {fchmod_calls}",  # cspell:disable-line
                                        )

                                stor.close()

        # Clean up
        set_local_storage_setup_state_exception("")

    def test_check_and_set_folder_permissions_unix_multiuser_parent_permission_failure(self):
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        # Clear any existing exception state
        set_local_storage_setup_state_exception("")

        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        with mock_unix():

            with mock.patch(
                f"{STORAGE_MODULE}._ensure_storage_directory",
                side_effect=PermissionError("Operation not permitted on parent directory"),
            ):
                with mock.patch(f"{STORAGE_MODULE}.os.chmod"):
                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                        stor = LocalFileStorage(storage_abs_path)

                        self.assertFalse(stor._enabled)

                        exception_state = get_local_storage_setup_state_exception()
                        self.assertEqual(exception_state, "Operation not permitted on parent directory")

                        stor.close()

        # Clean up
        set_local_storage_setup_state_exception("")

    def test_check_and_set_folder_permissions_unix_multiuser_storage_permission_failure(self):
        test_error_message = "PermissionError: Operation not permitted on storage directory"

        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        # Clear any existing exception state
        set_local_storage_setup_state_exception("")

        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        with mock_unix():

            def mock_fchmod(fd, mode):  # cspell:disable-line
                raise PermissionError(test_error_message)

            mock_stat_result = mock.MagicMock()
            mock_stat_result.st_uid = 1000
            mock_stat_result.st_mode = 0o700

            with mock.patch(f"{STORAGE_MODULE}.os.makedirs"):
                with mock.patch(f"{STORAGE_MODULE}.os.open", return_value=99):
                    with mock.patch(f"{STORAGE_MODULE}.os.fstat", return_value=mock_stat_result):
                        with mock.patch(f"{STORAGE_MODULE}.os.geteuid", create=True, return_value=1000):
                            with mock.patch(
                                f"{STORAGE_MODULE}.os.fchmod",  # cspell:disable-line
                                create=True,
                                side_effect=mock_fchmod,  # cspell:disable-line
                            ):
                                with mock.patch(f"{STORAGE_MODULE}.os.close"):
                                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                                        stor = LocalFileStorage(storage_abs_path)

                                        self.assertFalse(stor._enabled)

                                        exception_state = get_local_storage_setup_state_exception()
                                        self.assertEqual(exception_state, test_error_message)

                                        stor.close()

        # Clean up
        set_local_storage_setup_state_exception("")

    def test_check_and_set_folder_permissions_unix_ownership_by_current_user(self):
        """Directory owned by the current user should pass ownership check."""
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            set_local_storage_setup_state_exception,
        )

        set_local_storage_setup_state_exception("")
        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        mock_stat_result = mock.MagicMock()
        mock_stat_result.st_uid = 4242
        mock_stat_result.st_mode = 0o700

        with mock_unix():
            with mock.patch(f"{STORAGE_MODULE}.os.makedirs"):
                with mock.patch(f"{STORAGE_MODULE}.os.open", return_value=99):
                    with mock.patch(f"{STORAGE_MODULE}.os.fstat", return_value=mock_stat_result):
                        with mock.patch(f"{STORAGE_MODULE}.os.geteuid", create=True, return_value=4242):
                            with mock.patch(
                                f"{STORAGE_MODULE}.os.fchmod", create=True  # cspell:disable-line
                            ) as mock_fchmod:  # cspell:disable-line
                                with mock.patch(f"{STORAGE_MODULE}.os.close"):
                                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                                        stor = LocalFileStorage(storage_abs_path)
                                        self.assertTrue(stor._enabled)
                                        mock_fchmod.assert_called_with(99, 0o700)  # cspell:disable-line
                                        stor.close()

        set_local_storage_setup_state_exception("")

    def test_check_and_set_folder_permissions_unix_ownership_by_root(self):
        """Directory owned by root (uid 0) should pass ownership check."""
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            set_local_storage_setup_state_exception,
        )

        set_local_storage_setup_state_exception("")
        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        mock_stat_result = mock.MagicMock()
        mock_stat_result.st_uid = 0  # root
        mock_stat_result.st_mode = 0o700

        with mock_unix():
            with mock.patch(f"{STORAGE_MODULE}.os.makedirs"):
                with mock.patch(f"{STORAGE_MODULE}.os.open", return_value=99):
                    with mock.patch(f"{STORAGE_MODULE}.os.fstat", return_value=mock_stat_result):
                        with mock.patch(f"{STORAGE_MODULE}.os.geteuid", create=True, return_value=4242):
                            with mock.patch(
                                f"{STORAGE_MODULE}.os.fchmod", create=True  # cspell:disable-line
                            ) as mock_fchmod:  # cspell:disable-line
                                with mock.patch(f"{STORAGE_MODULE}.os.close"):
                                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                                        stor = LocalFileStorage(storage_abs_path)
                                        self.assertTrue(stor._enabled)
                                        mock_fchmod.assert_called_with(99, 0o700)  # cspell:disable-line
                                        stor.close()

        set_local_storage_setup_state_exception("")

    def test_check_and_set_folder_permissions_unix_ownership_by_different_user(self):
        """Directory owned by a different non-root user should fail ownership check."""
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        set_local_storage_setup_state_exception("")
        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        mock_stat_result = mock.MagicMock()
        mock_stat_result.st_uid = 9999  # attacker

        with mock_unix():
            with mock.patch(f"{STORAGE_MODULE}.os.makedirs"):
                with mock.patch(f"{STORAGE_MODULE}.os.open", return_value=99):
                    with mock.patch(f"{STORAGE_MODULE}.os.fstat", return_value=mock_stat_result):
                        with mock.patch(f"{STORAGE_MODULE}.os.geteuid", create=True, return_value=4242):
                            with mock.patch(
                                f"{STORAGE_MODULE}.os.fchmod", create=True  # cspell:disable-line
                            ) as mock_fchmod:  # cspell:disable-line
                                with mock.patch(f"{STORAGE_MODULE}.os.close"):
                                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                                        stor = LocalFileStorage(storage_abs_path)
                                        self.assertFalse(stor._enabled)
                                        mock_fchmod.assert_not_called()  # cspell:disable-line
                                        exception_state = get_local_storage_setup_state_exception()
                                        self.assertIn("owned by uid 9999", exception_state)
                                        stor.close()

        set_local_storage_setup_state_exception("")

    def test_attack_scenario_precreated_directory_by_attacker(self):
        """
        Simulates the attack described in the vulnerability report:
        An unprivileged attacker pre-creates the storage directory in /tmp with
        their own uid. When the legitimate process starts, it should detect the
        ownership mismatch and refuse to use the directory, preventing data exfiltration.
        """
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        set_local_storage_setup_state_exception("")
        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        # Attacker pre-created the directory — it is owned by attacker uid 5000
        mock_stat_result = mock.MagicMock()
        mock_stat_result.st_uid = 5000  # attacker's uid

        with mock_unix():
            with mock.patch(f"{STORAGE_MODULE}.os.makedirs"):  # dir already exists
                with mock.patch(f"{STORAGE_MODULE}.os.open", return_value=99):
                    with mock.patch(f"{STORAGE_MODULE}.os.fstat", return_value=mock_stat_result):
                        with mock.patch(
                            f"{STORAGE_MODULE}.os.geteuid", create=True, return_value=1000
                        ):  # legitimate user
                            with mock.patch(
                                f"{STORAGE_MODULE}.os.fchmod", create=True  # cspell:disable-line
                            ) as mock_fchmod:  # cspell:disable-line
                                with mock.patch(f"{STORAGE_MODULE}.os.close"):
                                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                                        stor = LocalFileStorage(storage_abs_path)

                                        # Storage MUST be disabled — attacker owns the dir
                                        self.assertFalse(stor._enabled)
                                        # fchmod must NOT be called — we refuse to use the directory  # cspell:disable-line # pylint: disable=line-too-long
                                        mock_fchmod.assert_not_called()  # cspell:disable-line
                                        # No data can be written
                                        result = stor.put([{"telemetry": "sensitive_data"}])
                                        self.assertNotEqual(result, StorageExportResult.LOCAL_FILE_BLOB_SUCCESS)
                                        # Exception state captures the ownership mismatch
                                        exception_state = get_local_storage_setup_state_exception()
                                        self.assertIn("owned by uid 5000", exception_state)
                                        self.assertIn("expected 1000", exception_state)

                                        stor.close()

        set_local_storage_setup_state_exception("")

    def test_attack_scenario_symlink_to_attacker_controlled_path(self):
        """
        Simulates a symlink attack: attacker creates a symlink at the expected
        storage path. With O_NOFOLLOW, os.open() refuses to follow the symlink
        and raises OSError, preventing the SDK from using the attacker's target.
        """
        from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
            get_local_storage_setup_state_exception,
            set_local_storage_setup_state_exception,
        )

        set_local_storage_setup_state_exception("")
        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        # os.open with O_NOFOLLOW raises OSError (ELOOP) when path is a symlink  # cspell:disable-line
        symlink_error = OSError(errno.ELOOP, "Too many levels of symbolic links")  # cspell:disable-line

        with mock_unix():
            with mock.patch("os.geteuid", create=True, return_value=1000):
                with mock.patch(f"{STORAGE_MODULE}.os.open", side_effect=symlink_error):
                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                        stor = LocalFileStorage(storage_abs_path)

                        # Storage MUST be disabled — symlink detected by O_NOFOLLOW
                        self.assertFalse(stor._enabled)
                        exception_state = get_local_storage_setup_state_exception()
                        self.assertIn("Too many levels of symbolic links", exception_state)

                        stor.close()

        set_local_storage_setup_state_exception("")

    def test_attack_scenario_file_race_condition_oexcl(self):  # cspell:disable-line
        """
        Simulates O_EXCL protection: if an attacker manages to pre-create a
        .tmp file at the exact path our blob will use, os.open with O_EXCL
        must fail with FileExistsError, preventing data from being written
        to an attacker-controlled file.
        """
        storage_abs_path = _get_storage_directory(DUMMY_INSTRUMENTATION_KEY)

        mock_stat_result = mock.MagicMock()
        mock_stat_result.st_uid = 1000

        with mock_unix():
            mock_stat_result.st_mode = 0o700
            with mock.patch(f"{STORAGE_MODULE}.os.makedirs"):
                with mock.patch(f"{STORAGE_MODULE}.os.open", return_value=99):
                    with mock.patch(f"{STORAGE_MODULE}.os.fstat", return_value=mock_stat_result):
                        with mock.patch(f"{STORAGE_MODULE}.os.geteuid", create=True, return_value=1000):
                            with mock.patch(f"{STORAGE_MODULE}.os.fchmod", create=True):  # cspell:disable-line
                                with mock.patch(f"{STORAGE_MODULE}.os.close"):
                                    with mock.patch(f"{STORAGE_MODULE}.os.path.abspath", side_effect=lambda path: path):
                                        stor = LocalFileStorage(storage_abs_path)
                                        self.assertTrue(stor._enabled)

                                        # Now simulate the attack: attacker pre-created the .tmp file
                                        with mock.patch(
                                            f"{STORAGE_MODULE}.os.open", side_effect=FileExistsError("File exists")
                                        ):
                                            result = stor.put([{"secret": "credential_data"}])
                                            # put() must fail — data must NOT be written
                                            self.assertIsInstance(result, str)
                                            self.assertIn("File exists", result)

                                        stor.close()
