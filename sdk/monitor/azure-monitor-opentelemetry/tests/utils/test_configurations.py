# Copyright The OpenTelemetry Authors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from os import environ
from unittest import TestCase
from unittest.mock import patch
from logging import Formatter

from opentelemetry.sdk.environment_variables import (
    OTEL_EXPERIMENTAL_RESOURCE_DETECTORS,
    OTEL_TRACES_SAMPLER_ARG,
    OTEL_TRACES_SAMPLER,
)
from opentelemetry.instrumentation.environment_variables import (
    OTEL_PYTHON_DISABLED_INSTRUMENTATIONS,
)
from opentelemetry.sdk.trace.sampling import ALWAYS_OFF, ALWAYS_ON, ParentBased, TraceIdRatioBased
from opentelemetry.environment_variables import (
    OTEL_LOGS_EXPORTER,
    OTEL_METRICS_EXPORTER,
    OTEL_TRACES_EXPORTER,
)
from opentelemetry.sdk.resources import Resource
from azure.monitor.opentelemetry._utils.configurations import (
    _get_configurations,
    _get_sampler_from_name,
)
from azure.monitor.opentelemetry._constants import LOGGER_NAME_ENV_ARG, LOGGING_FORMAT_ENV_ARG
from azure.monitor.opentelemetry._constants import (
    RATE_LIMITED_SAMPLER,
    FIXED_PERCENTAGE_SAMPLER,
    ENABLE_TRACE_BASED_SAMPLING_ARG,
    ALWAYS_OFF_SAMPLER,
    ALWAYS_ON_SAMPLER,
    PARENT_BASED_ALWAYS_OFF_SAMPLER,
    PARENT_BASED_ALWAYS_ON_SAMPLER,
    METRIC_READERS_ARG,
)

from azure.monitor.opentelemetry._version import VERSION


TEST_DEFAULT_RESOURCE = Resource({"test.attributes.1": "test_value_1", "test.attributes.2": "test_value_2"})
TEST_CUSTOM_RESOURCE = Resource({"test.attributes.2": "test_value_4", "test.attributes.3": "test_value_3"})
TEST_MERGED_RESOURCE = Resource(
    {"test.attributes.1": "test_value_1", "test.attributes.2": "test_value_4", "test.attributes.3": "test_value_3"}
)


# pylint: disable=too-many-public-methods, unused-argument
class TestConfigurations(TestCase):
    @patch.dict("os.environ", {}, clear=True)
    @patch(
        "azure.monitor.opentelemetry._utils.configurations._PREVIEW_INSTRUMENTED_LIBRARIES",
        ("previewlib1", "previewlib2"),
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_MERGED_RESOURCE)
    def test_get_configurations(self, resource_create_mock):
        configurations = _get_configurations(
            connection_string="test_cs",
            credential="test_credential",
            resource=TEST_CUSTOM_RESOURCE,
            storage_directory="test_directory",
            sampling_ratio=0.5,
            instrumentation_options={
                "flask": {
                    "enabled": False,
                }
            },
            enable_live_metrics=False,
            enable_performance_counters=False,
            views=["test_view"],
            logger_name="test_logger",
            span_processors=["test_processor"],
            log_record_processors=["test_log_record_processor"],
            metric_readers=["test_metric_reader"],
            enable_trace_based_sampling_for_logs=True,
        )

        self.assertEqual(configurations["connection_string"], "test_cs")
        self.assertEqual(configurations["distro_version"], VERSION)
        self.assertEqual(configurations["disable_logging"], False)
        self.assertEqual(configurations["disable_metrics"], False)
        self.assertEqual(configurations["disable_tracing"], False)
        self.assertEqual(configurations["resource"].attributes, TEST_MERGED_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "azure_app_service,azure_vm")
        resource_create_mock.assert_called_once_with(TEST_CUSTOM_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_ratio"], 0.5)
        self.assertEqual(configurations["credential"], "test_credential")
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": True},
                "django": {"enabled": True},
                "fastapi": {"enabled": True},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": True},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
                "previewlib1": {"enabled": False},
                "previewlib2": {"enabled": False},
            },
        )
        self.assertEqual(configurations["storage_directory"], "test_directory")
        self.assertEqual(configurations["enable_live_metrics"], False)
        self.assertEqual(configurations["enable_performance_counters"], False)
        self.assertEqual(configurations["views"], ["test_view"])
        self.assertEqual(configurations["logger_name"], "test_logger")
        self.assertEqual(configurations["span_processors"], ["test_processor"])
        self.assertEqual(configurations["log_record_processors"], ["test_log_record_processor"])
        self.assertEqual(configurations[METRIC_READERS_ARG], ["test_metric_reader"])
        self.assertEqual(configurations[ENABLE_TRACE_BASED_SAMPLING_ARG], True)

    @patch.dict("os.environ", {}, clear=True)
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_defaults(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], False)
        self.assertEqual(configurations["disable_metrics"], False)
        self.assertEqual(configurations["disable_tracing"], False)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": True},
                "django": {"enabled": True},
                "fastapi": {"enabled": True},
                "flask": {"enabled": True},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": True},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "azure_app_service,azure_vm")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["traces_per_second"], 5.0)
        self.assertTrue("credential" not in configurations)
        self.assertTrue("storage_directory" not in configurations)
        self.assertEqual(configurations["enable_live_metrics"], True)
        self.assertEqual(configurations["enable_performance_counters"], True)
        self.assertEqual(configurations["logger_name"], "")
        self.assertEqual(configurations["span_processors"], [])
        self.assertEqual(configurations["log_record_processors"], [])
        self.assertEqual(configurations["metric_readers"], [])
        self.assertEqual(configurations["views"], [])
        self.assertEqual(configurations[ENABLE_TRACE_BASED_SAMPLING_ARG], False)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER_ARG: "0.5",
            OTEL_TRACES_EXPORTER: "None",
            OTEL_LOGS_EXPORTER: "none",
            OTEL_METRICS_EXPORTER: "NONE",
            OTEL_EXPERIMENTAL_RESOURCE_DETECTORS: "custom_resource_detector",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], True)
        self.assertEqual(configurations["disable_metrics"], True)
        self.assertEqual(configurations["disable_tracing"], True)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": False},
                "django": {"enabled": True},
                "fastapi": {"enabled": False},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": False},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "custom_resource_detector")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["traces_per_second"], 5.0)

    @patch.dict(
        "os.environ",
        {
            OTEL_TRACES_SAMPLER: FIXED_PERCENTAGE_SAMPLER,
            OTEL_TRACES_SAMPLER_ARG: "Half",
            OTEL_TRACES_EXPORTER: "False",
            OTEL_LOGS_EXPORTER: "no",
            OTEL_METRICS_EXPORTER: "True",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_validation(self, resource_create_mock):
        configurations = _get_configurations()
        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], False)
        self.assertEqual(configurations["disable_metrics"], False)
        self.assertEqual(configurations["disable_tracing"], False)
        self.assertEqual(configurations["sampling_ratio"], 1.0)

    @patch.dict(
        "os.environ",
        {
            OTEL_TRACES_SAMPLER: "microsoft.fixed.percentage",
            OTEL_TRACES_SAMPLER_ARG: "10.45",
            OTEL_TRACES_EXPORTER: "False",
            OTEL_LOGS_EXPORTER: "no",
            OTEL_METRICS_EXPORTER: "True",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_validation_check_backward_compatibility(self, resource_create_mock):
        configurations = _get_configurations()
        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], False)
        self.assertEqual(configurations["disable_metrics"], False)
        self.assertEqual(configurations["disable_tracing"], False)
        self.assertEqual(configurations["sampling_ratio"], 1.0)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "django , urllib3,previewlib1,azure_sdk",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    @patch(
        "azure.monitor.opentelemetry._utils.configurations._PREVIEW_INSTRUMENTED_LIBRARIES",
        ("previewlib1", "previewlib2"),
    )
    def test_merge_instrumentation_options_conflict(self, resource_create_mock):
        configurations = _get_configurations(
            instrumentation_options={
                "azure_sdk": {"enabled": True},
                "django": {"enabled": True},
                "fastapi": {"enabled": True},
                "flask": {"enabled": False},
                "previewlib1": {"enabled": True},
            }
        )

        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": True},  # Explicit configuration takes priority
                "django": {"enabled": True},  # Explicit configuration takes priority
                "fastapi": {"enabled": True},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "previewlib1": {"enabled": True},  # Explicit configuration takes priority
                "previewlib2": {"enabled": False},
                "requests": {"enabled": True},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": False},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )

    @patch.dict("os.environ", {}, clear=True)
    @patch(
        "azure.monitor.opentelemetry._utils.configurations._PREVIEW_INSTRUMENTED_LIBRARIES",
        ("previewlib1", "previewlib2"),
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_merge_instrumentation_options_extra_args(self, resource_create_mock):
        configurations = _get_configurations(
            instrumentation_options={
                "django": {"enabled": True},
                "fastapi": {"enabled": True, "foo": "bar"},
                "flask": {"enabled": False, "foo": "bar"},
                "psycopg2": {"foo": "bar"},
                "previewlib1": {"enabled": True, "foo": "bar"},
                "previewlib2": {"foo": "bar"},
            }
        )

        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": True},
                "django": {"enabled": True},
                "fastapi": {"enabled": True, "foo": "bar"},
                "flask": {"enabled": False, "foo": "bar"},
                "psycopg2": {"enabled": True, "foo": "bar"},
                "previewlib1": {"enabled": True, "foo": "bar"},
                "previewlib2": {"enabled": False, "foo": "bar"},
                "requests": {"enabled": True},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )

    @patch.dict(
        "os.environ",
        {
            LOGGER_NAME_ENV_ARG: "test_env_logger",
        },
        clear=True,
    )
    def test_get_configurations_logger_name_env_var(self):
        configurations = _get_configurations()

        self.assertEqual(configurations["logger_name"], "test_env_logger")

    @patch.dict(
        "os.environ",
        {
            LOGGER_NAME_ENV_ARG: "test_env_logger",
        },
        clear=True,
    )
    def test_get_configurations_logger_name_param_overrides_env_var(self):
        configurations = _get_configurations(logger_name="test_param_logger")

        self.assertEqual(configurations["logger_name"], "test_param_logger")

    @patch.dict(
        "os.environ",
        {
            LOGGING_FORMAT_ENV_ARG: "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        },
        clear=True,
    )
    def test_get_configurations_logging_format_env_var(self):
        configurations = _get_configurations()

        formatter = configurations["logging_formatter"]
        self.assertIsNotNone(formatter)
        self.assertIsInstance(formatter, Formatter)
        # Test that the formatter works correctly with a sample log record
        import logging

        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="test message",
            args=(),
            exc_info=None,
        )
        # Type assertion for mypy
        assert isinstance(formatter, Formatter)
        formatted = formatter.format(record)
        self.assertIn("test_logger", formatted)
        self.assertIn("INFO", formatted)
        self.assertIn("test message", formatted)

    @patch.dict(
        "os.environ",
        {
            LOGGING_FORMAT_ENV_ARG: "invalid format %(nonexistent)z",
        },
        clear=True,
    )
    @patch("azure.monitor.opentelemetry._utils.configurations._logger")
    def test_get_configurations_logging_format_env_var_invalid_format(self, mock_logger):
        configurations = _get_configurations()

        # Should be None when format is invalid
        self.assertIsNone(configurations.get("logging_formatter"))
        # Should log a warning
        mock_logger.warning.assert_called_once()
        call_args = mock_logger.warning.call_args[0]
        self.assertIn("Exception occurred when creating logging Formatter", call_args[0])
        self.assertIn("invalid format %(nonexistent)z", call_args[1])

    @patch.dict(
        "os.environ",
        {
            LOGGING_FORMAT_ENV_ARG: "%(asctime)s - %(message)s",
        },
        clear=True,
    )
    def test_get_configurations_logging_format_param_overrides_env_var(self):

        custom_formatter = Formatter("%(levelname)s: %(message)s")
        configurations = _get_configurations(logging_formatter=custom_formatter)

        # Parameter should override environment variable
        self.assertEqual(configurations["logging_formatter"], custom_formatter)

    @patch.dict(
        "os.environ",
        {
            LOGGING_FORMAT_ENV_ARG: "%(asctime)s - %(message)s",
        },
        clear=True,
    )
    def test_get_configurations_logging_format_invalid_param_uses_env_var(self):
        configurations = _get_configurations(logging_formatter="not_a_formatter")

        # Invalid parameter should be set to None, but env var should still be used
        self.assertIsNone(configurations["logging_formatter"])

    @patch.dict("os.environ", {}, clear=True)
    def test_get_configurations_logging_format_no_env_var(self):
        configurations = _get_configurations()

        # Should not have logging_formatter key when no env var is set
        self.assertNotIn("logging_formatter", configurations)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: RATE_LIMITED_SAMPLER,
            OTEL_TRACES_SAMPLER_ARG: "0.5",
            OTEL_TRACES_EXPORTER: "None",
            OTEL_LOGS_EXPORTER: "none",
            OTEL_METRICS_EXPORTER: "NONE",
            OTEL_EXPERIMENTAL_RESOURCE_DETECTORS: "custom_resource_detector",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_rate_limited(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], True)
        self.assertEqual(configurations["disable_metrics"], True)
        self.assertEqual(configurations["disable_tracing"], True)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": False},
                "django": {"enabled": True},
                "fastapi": {"enabled": False},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": False},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "custom_resource_detector")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["traces_per_second"], 0.5)

    @patch.dict("os.environ", {}, clear=True)
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_rate_limited_sampler_param(self, resource_create_mock):
        configurations = _get_configurations(traces_per_second=2.5)

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], False)
        self.assertEqual(configurations["disable_metrics"], False)
        self.assertEqual(configurations["disable_tracing"], False)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": True},
                "django": {"enabled": True},
                "fastapi": {"enabled": True},
                "flask": {"enabled": True},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": True},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "azure_app_service,azure_vm")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["traces_per_second"], 2.5)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER_ARG: "34",
            OTEL_TRACES_EXPORTER: "None",
            OTEL_LOGS_EXPORTER: "none",
            OTEL_METRICS_EXPORTER: "NONE",
            OTEL_EXPERIMENTAL_RESOURCE_DETECTORS: "custom_resource_detector",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_no_preference(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], True)
        self.assertEqual(configurations["disable_metrics"], True)
        self.assertEqual(configurations["disable_tracing"], True)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": False},
                "django": {"enabled": True},
                "fastapi": {"enabled": False},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": False},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "custom_resource_detector")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["traces_per_second"], 5.0)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER_ARG: "2 traces per second",
            OTEL_TRACES_EXPORTER: "None",
            OTEL_LOGS_EXPORTER: "none",
            OTEL_METRICS_EXPORTER: "NONE",
            OTEL_EXPERIMENTAL_RESOURCE_DETECTORS: "custom_resource_detector",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_check_default(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], True)
        self.assertEqual(configurations["disable_metrics"], True)
        self.assertEqual(configurations["disable_tracing"], True)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": False},
                "django": {"enabled": True},
                "fastapi": {"enabled": False},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": False},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "custom_resource_detector")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["traces_per_second"], 5.0)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: FIXED_PERCENTAGE_SAMPLER,
            OTEL_TRACES_SAMPLER_ARG: "0.9",
            OTEL_TRACES_EXPORTER: "None",
            OTEL_LOGS_EXPORTER: "none",
            OTEL_METRICS_EXPORTER: "NONE",
            OTEL_EXPERIMENTAL_RESOURCE_DETECTORS: "custom_resource_detector",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_fixed_percentage(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], True)
        self.assertEqual(configurations["disable_metrics"], True)
        self.assertEqual(configurations["disable_tracing"], True)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": False},
                "django": {"enabled": True},
                "fastapi": {"enabled": False},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": False},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "custom_resource_detector")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["sampling_ratio"], 0.9)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: ALWAYS_ON_SAMPLER,
            OTEL_TRACES_EXPORTER: "None",
            OTEL_LOGS_EXPORTER: "none",
            OTEL_METRICS_EXPORTER: "NONE",
            OTEL_EXPERIMENTAL_RESOURCE_DETECTORS: "custom_resource_detector",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_always_on(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["disable_logging"], True)
        self.assertEqual(configurations["disable_metrics"], True)
        self.assertEqual(configurations["disable_tracing"], True)
        self.assertEqual(
            configurations["instrumentation_options"],
            {
                "azure_sdk": {"enabled": False},
                "django": {"enabled": True},
                "fastapi": {"enabled": False},
                "flask": {"enabled": False},
                "psycopg2": {"enabled": True},
                "requests": {"enabled": False},
                "urllib": {"enabled": True},
                "urllib3": {"enabled": True},
                "httpx": {"enabled": True},
                "httpx2": {"enabled": True},
            },
        )
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(environ[OTEL_EXPERIMENTAL_RESOURCE_DETECTORS], "custom_resource_detector")
        resource_create_mock.assert_called_once_with()
        self.assertEqual(configurations["sampling_arg"], 1.0)
        self.assertEqual(configurations["sampler_type"], "always_on")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: ALWAYS_OFF_SAMPLER,
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_always_off(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 0.0)
        self.assertEqual(configurations["sampler_type"], "always_off")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "trace_id_ratio",
            OTEL_TRACES_SAMPLER_ARG: "3.5",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_trace_id_ratio_incorrect_value(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 1.0)
        self.assertEqual(configurations["sampler_type"], "trace_id_ratio")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "trace_id_ratio",
            OTEL_TRACES_SAMPLER_ARG: ".75",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_trace_id_ratio(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 0.75)
        self.assertEqual(configurations["sampler_type"], "trace_id_ratio")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "trace_id_ratio",
            OTEL_TRACES_SAMPLER_ARG: "sampler",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_trace_id_ratio_non_numeric_value(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 1.0)
        self.assertEqual(configurations["sampler_type"], "trace_id_ratio")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: PARENT_BASED_ALWAYS_ON_SAMPLER,
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_parentbased_always_on(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 1.0)
        self.assertEqual(configurations["sampler_type"], "parentbased_always_on")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: PARENT_BASED_ALWAYS_OFF_SAMPLER,
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_parentbased_always_off(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 0.0)
        self.assertEqual(configurations["sampler_type"], "parentbased_always_off")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "parentbased_trace_id_ratio",
            OTEL_TRACES_SAMPLER_ARG: "0.89",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_parentbased_trace_id_ratio(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 0.89)
        self.assertEqual(configurations["sampler_type"], "parentbased_trace_id_ratio")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "parentbased_trace_id_ratio",
            OTEL_TRACES_SAMPLER_ARG: "9.45",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_parentbased_trace_id_ratio_with_out_of_bounds_value(
        self, resource_create_mock
    ):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 1.0)
        self.assertEqual(configurations["sampler_type"], "parentbased_trace_id_ratio")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "parentbased_trace_id_ratio",
            OTEL_TRACES_SAMPLER_ARG: "non-numeric-value",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_parentbased_trace_id_ratio_non_numeric_value(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 1.0)
        self.assertEqual(configurations["sampler_type"], "parentbased_trace_id_ratio")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "parentbased_trace_id_ratio",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_parentbased_trace_id_ratio_no_sampler_argument(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["sampling_arg"], 1.0)
        self.assertEqual(configurations["sampler_type"], "parentbased_trace_id_ratio")

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "traceidratio",
            OTEL_TRACES_SAMPLER_ARG: "0.25",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_otel_spec_traceidratio(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertEqual(configurations["sampling_arg"], 0.25)
        self.assertEqual(configurations["sampler_type"], "traceidratio")
        self.assertTrue("traces_per_second" not in configurations)

        sampler = _get_sampler_from_name(configurations["sampler_type"], configurations["sampling_arg"])
        self.assertIsInstance(sampler, TraceIdRatioBased)
        self.assertEqual(sampler._rate, 0.25)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
            OTEL_TRACES_SAMPLER: "parentbased_traceidratio",
            OTEL_TRACES_SAMPLER_ARG: "0.25",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_otel_spec_parentbased_traceidratio(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertEqual(configurations["sampling_arg"], 0.25)
        self.assertEqual(configurations["sampler_type"], "parentbased_traceidratio")
        self.assertTrue("traces_per_second" not in configurations)

        sampler = _get_sampler_from_name(configurations["sampler_type"], configurations["sampling_arg"])
        self.assertIsInstance(sampler, ParentBased)
        self.assertIsInstance(sampler._root, TraceIdRatioBased)
        self.assertEqual(sampler._root._rate, 0.25)

    @patch.dict(
        "os.environ",
        {
            OTEL_PYTHON_DISABLED_INSTRUMENTATIONS: "flask,requests,fastapi,azure_sdk",
        },
        clear=True,
    )
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_no_sampling_env_set(self, resource_create_mock):
        configurations = _get_configurations()

        self.assertTrue("connection_string" not in configurations)
        self.assertEqual(configurations["resource"].attributes, TEST_DEFAULT_RESOURCE.attributes)
        self.assertEqual(configurations["traces_per_second"], 5.0)

    @patch.dict("os.environ", {OTEL_TRACES_SAMPLER_ARG: "0.25"}, clear=True)
    @patch("opentelemetry.sdk.resources.Resource.create", return_value=TEST_DEFAULT_RESOURCE)
    def test_get_configurations_env_vars_sampler_names(self, resource_create_mock):
        test_cases = (
            ("always_on", {"sampler_type": "always_on", "sampling_arg": 1.0}),
            ("ALWAYS_ON", {"sampler_type": "always_on", "sampling_arg": 1.0}),
            (" Always_Off ", {"sampler_type": "always_off", "sampling_arg": 0.0}),
            (" \ttraceidratio\n", {"sampler_type": "traceidratio", "sampling_arg": 0.25}),
            ("TraceIdRatio", {"sampler_type": "traceidratio", "sampling_arg": 0.25}),
            ("TRACE_ID_RATIO", {"sampler_type": "trace_id_ratio", "sampling_arg": 0.25}),
            ("ParentBased_Always_On", {"sampler_type": "parentbased_always_on", "sampling_arg": 1.0}),
            (" PARENTBASED_ALWAYS_OFF ", {"sampler_type": "parentbased_always_off", "sampling_arg": 0.0}),
            (" ParentBased_TraceIdRatio ", {"sampler_type": "parentbased_traceidratio", "sampling_arg": 0.25}),
            ("PARENTBASED_TRACE_ID_RATIO", {"sampler_type": "parentbased_trace_id_ratio", "sampling_arg": 0.25}),
            (" Microsoft.Rate_Limited ", {"traces_per_second": 0.25}),
            ("MICROSOFT.FIXED_PERCENTAGE", {"sampling_ratio": 0.25}),
            (" Microsoft.Fixed.Percentage ", {"sampling_ratio": 0.25}),
            ("", {"traces_per_second": 5.0}),
            (" \t\n", {"traces_per_second": 5.0}),
            ("Not_A_Sampler", {"traces_per_second": 5.0}),
            ("always on", {"traces_per_second": 5.0}),
            ("ALWAYS_ ON", {"traces_per_second": 5.0}),
            ("TRACE-ID-RATIO", {"traces_per_second": 5.0}),
            ("traceidratio_extra", {"traces_per_second": 5.0}),
            ("parentbased_ traceidratio", {"traces_per_second": 5.0}),
            ("microsoft.fixed-percentage", {"traces_per_second": 5.0}),
        )
        for sampler_type, expected in test_cases:
            with self.subTest(sampler=sampler_type):
                environ[OTEL_TRACES_SAMPLER] = sampler_type
                configurations = _get_configurations()

                for key in ("sampler_type", "sampling_arg", "sampling_ratio", "traces_per_second"):
                    if key in expected:
                        self.assertEqual(configurations[key], expected[key])
                    else:
                        self.assertTrue(key not in configurations)

    # Tests for the _get_sampler_from_name function
    def test_get_sampler_from_name_always_on_off(self):
        self.assertIs(_get_sampler_from_name(ALWAYS_ON_SAMPLER, None), ALWAYS_ON)
        self.assertIs(_get_sampler_from_name(ALWAYS_OFF_SAMPLER, None), ALWAYS_OFF)

    def test_get_sampler_from_name_trace_id_ratio(self):
        sampler = _get_sampler_from_name("trace_id_ratio", "0.3")
        self.assertIsInstance(sampler, TraceIdRatioBased)
        self.assertEqual(sampler._rate, 0.3)

    def test_get_sampler_from_name_trace_id_ratio_defaults_to_one(self):
        sampler = _get_sampler_from_name("trace_id_ratio", None)
        self.assertIsInstance(sampler, TraceIdRatioBased)
        self.assertEqual(sampler._rate, 1.0)

    def test_get_sampler_from_name_parent_based_fixed(self):
        sampler_on = _get_sampler_from_name(PARENT_BASED_ALWAYS_ON_SAMPLER, None)
        sampler_off = _get_sampler_from_name(PARENT_BASED_ALWAYS_OFF_SAMPLER, None)

        self.assertIsInstance(sampler_on, ParentBased)
        self.assertIs(sampler_on._root, ALWAYS_ON)

        self.assertIsInstance(sampler_off, ParentBased)
        self.assertIs(sampler_off._root, ALWAYS_OFF)

    def test_get_sampler_from_name_parent_based_trace_id_ratio(self):
        sampler = _get_sampler_from_name("parentbased_trace_id_ratio", "0.25")
        self.assertIsInstance(sampler, ParentBased)
        self.assertIsInstance(sampler._root, TraceIdRatioBased)
        self.assertEqual(sampler._root._rate, 0.25)

    def test_get_sampler_from_name_parent_based_trace_id_ratio_defaults(self):
        sampler = _get_sampler_from_name("parentbased_trace_id_ratio", None)
        self.assertIsInstance(sampler._root, TraceIdRatioBased)
        self.assertEqual(sampler._root._rate, 1.0)

    def test_get_sampler_from_name_invalid_type_defaults_parentbased_always_on(self):
        sampler = _get_sampler_from_name("not-a-sampler", None)
        self.assertIsInstance(sampler, ParentBased)
        self.assertIs(sampler._root, ALWAYS_ON)
