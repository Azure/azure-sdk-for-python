# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# --------------------------------------------------------------------------

"""Integration tests for psycopg2 instrumentation.

Validates that psycopg2 is registered in the distro's supported library list
and that the Psycopg2Instrumentor wraps and restores ``psycopg2.connect``.
"""

import unittest

import psycopg2
from opentelemetry.instrumentation.psycopg2 import Psycopg2Instrumentor

from azure.monitor.opentelemetry._constants import _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES


class TestPsycopg2InstrumentationConfig(unittest.TestCase):
    def test_psycopg2_in_supported_libraries(self):
        self.assertIn("psycopg2", _ALL_SUPPORTED_INSTRUMENTED_LIBRARIES)


class TestPsycopg2InstrumentorLifecycle(unittest.TestCase):
    def setUp(self):
        self.instrumentor = Psycopg2Instrumentor()
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def tearDown(self):
        if self.instrumentor.is_instrumented_by_opentelemetry:
            self.instrumentor.uninstrument()

    def test_instrument_and_uninstrument(self):
        original_connect = psycopg2.connect

        self.instrumentor.instrument()
        self.assertTrue(self.instrumentor.is_instrumented_by_opentelemetry)
        self.assertIsNot(psycopg2.connect, original_connect)

        self.instrumentor.uninstrument()
        self.assertFalse(self.instrumentor.is_instrumented_by_opentelemetry)
        self.assertIs(psycopg2.connect, original_connect)

    def test_instrumentation_dependencies(self):
        deps = self.instrumentor.instrumentation_dependencies()
        self.assertIn("psycopg2", " ".join(deps))


if __name__ == "__main__":
    unittest.main()
