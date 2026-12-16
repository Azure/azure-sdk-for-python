# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# -------------------------------------------------------------------------

import subprocess
import sys
import textwrap
import unittest


class TestPackageLazyInit(unittest.TestCase):
    def _run_python(self, code: str) -> None:
        result = subprocess.run(
            [sys.executable, "-c", textwrap.dedent(code)],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=f"Subprocess failed (rc={result.returncode}):\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )

    def test_internal_imports_and_dir_stay_lazy(self):
        self._run_python(
            """
            import sys

            import azure.monitor.opentelemetry.exporter as exporter
            import azure.monitor.opentelemetry.exporter._configuration._state  # noqa: F401
            import azure.monitor.opentelemetry.exporter._constants  # noqa: F401
            from azure.monitor.opentelemetry.exporter._version import VERSION

            assert exporter.VERSION == VERSION
            assert exporter.__version__ == VERSION
            assert set(exporter.__all__).issubset(set(dir(exporter)))
            assert "azure.monitor.opentelemetry._configure" not in sys.modules
            assert "azure.monitor.opentelemetry.exporter.export._base" not in sys.modules
            assert "azure.monitor.opentelemetry.exporter.export.trace._sampling" not in sys.modules
            """
        )

    def test_per_symbol_lazy_isolation(self):
        self._run_python(
            """
            import sys

            from azure.monitor.opentelemetry.exporter import ApplicationInsightsSampler
            from azure.monitor.opentelemetry.exporter.export.trace._sampling import (
                ApplicationInsightsSampler as DirectSampler,
            )

            assert ApplicationInsightsSampler is DirectSampler
            assert "azure.monitor.opentelemetry.exporter.export._base" not in sys.modules
            assert "azure.monitor.opentelemetry.exporter.export.trace._rate_limited_sampling" not in sys.modules
            """
        )

    def test_named_wildcard_submodule_and_unknown_attr(self):
        self._run_python(
            """
            import sys

            import azure.monitor.opentelemetry.exporter as exporter

            try:
                getattr(exporter, "nonexistent_attr")
                raise AssertionError("Expected AttributeError")
            except AttributeError:
                pass

            try:
                exec("from azure.monitor.opentelemetry.exporter import nonexistent_attr", {})
                raise AssertionError("Expected ImportError")
            except ImportError:
                pass

            from azure.monitor.opentelemetry.exporter import _constants

            assert _constants is sys.modules["azure.monitor.opentelemetry.exporter._constants"]
            assert "azure.monitor.opentelemetry.exporter.export._base" not in sys.modules

            namespace = {}
            exec("from azure.monitor.opentelemetry.exporter import *", namespace)
            assert set(namespace) - {"__builtins__"} == set(exporter.__all__)

            from azure.monitor.opentelemetry.exporter.export.logs._exporter import AzureMonitorLogExporter
            from azure.monitor.opentelemetry.exporter.export.metrics._exporter import AzureMonitorMetricExporter
            from azure.monitor.opentelemetry.exporter.export.trace._exporter import AzureMonitorTraceExporter
            from azure.monitor.opentelemetry.exporter.export.trace._rate_limited_sampling import RateLimitedSampler
            from azure.monitor.opentelemetry.exporter.export.trace._sampling import ApplicationInsightsSampler

            expected = {
                "ApplicationInsightsSampler": ApplicationInsightsSampler,
                "RateLimitedSampler": RateLimitedSampler,
                "AzureMonitorMetricExporter": AzureMonitorMetricExporter,
                "AzureMonitorLogExporter": AzureMonitorLogExporter,
                "AzureMonitorTraceExporter": AzureMonitorTraceExporter,
            }
            for name, direct_cls in expected.items():
                assert namespace[name] is direct_cls
                assert getattr(exporter, name) is direct_cls
            """
        )
