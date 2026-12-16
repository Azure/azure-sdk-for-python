# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# -------------------------------------------------------------------------

import os
import subprocess
import sys
import textwrap
import unittest


class TestPackageLazyInit(unittest.TestCase):
    def _run_python(self, code: str, env=None) -> None:
        result = subprocess.run(
            [sys.executable, "-c", textwrap.dedent(code)],
            check=False,
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=f"Subprocess failed (rc={result.returncode}):\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )

    def test_lazy_init_preserves_version_attribution_without_overwriting(self):
        env = os.environ.copy()
        env.pop("AZURE_MONITOR_DISTRO_VERSION", None)
        env.pop("MICROSOFT_OPENTELEMETRY_VERSION", None)

        self._run_python(
            """
            import os
            import sys

            import azure.monitor.opentelemetry as distro
            import azure.monitor.opentelemetry._constants  # noqa: F401
            from azure.monitor.opentelemetry._version import VERSION
            from azure.monitor.opentelemetry.exporter import _utils

            assert distro.VERSION == VERSION
            assert distro.__version__ == VERSION
            assert os.environ.get("AZURE_MONITOR_DISTRO_VERSION") == VERSION
            sdk_version = _utils.azure_monitor_context["ai.internal.sdkVersion"]
            assert f"dst{VERSION}" in sdk_version, f"Unexpected sdkVersion: {sdk_version}"

            assert "configure_azure_monitor" in dir(distro)
            assert "azure.monitor.opentelemetry._configure" not in sys.modules
            assert "azure.monitor.opentelemetry.exporter.export._base" not in sys.modules

            # First access to configure_azure_monitor must not overwrite a post-import value.
            os.environ["AZURE_MONITOR_DISTRO_VERSION"] = "post-import-test-value"
            assert callable(distro.configure_azure_monitor)
            assert os.environ.get("AZURE_MONITOR_DISTRO_VERSION") == "post-import-test-value"
            """,
            env=env,
        )

    def test_lazy_exports_named_wildcard_identity_and_errors(self):
        self._run_python(
            """
            import sys

            import azure.monitor.opentelemetry as distro

            try:
                getattr(distro, "nonexistent_attr")
                raise AssertionError("Expected AttributeError")
            except AttributeError:
                pass

            try:
                exec("from azure.monitor.opentelemetry import nonexistent_attr", {})
                raise AssertionError("Expected ImportError")
            except ImportError:
                pass

            from azure.monitor.opentelemetry import _constants

            assert _constants is sys.modules["azure.monitor.opentelemetry._constants"]
            assert "azure.monitor.opentelemetry._configure" not in sys.modules

            from azure.monitor.opentelemetry import configure_azure_monitor
            from azure.monitor.opentelemetry._configure import (
                configure_azure_monitor as direct_configure_azure_monitor,
            )

            assert configure_azure_monitor is direct_configure_azure_monitor

            namespace = {}
            exec("from azure.monitor.opentelemetry import *", namespace)
            assert set(namespace) - {"__builtins__"} == set(distro.__all__)
            assert namespace["configure_azure_monitor"] is direct_configure_azure_monitor
            """
        )
