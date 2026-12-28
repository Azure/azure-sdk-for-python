# --------------------------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------------------------

import os
import sys
import sysconfig
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from coverage import CoverageData

from azpysdk.main import build_parser
from azpysdk.whl import whl


def test_disablecov_is_accepted_before_test_command():
    args = build_parser().parse_args(["--disablecov", "whl", "package"])

    assert args.disablecov


def test_whl_pytest_args_enable_package_coverage():
    check = whl()
    args = SimpleNamespace(
        command="whl",
        disablecov=False,
        mark_arg=None,
        pytest_args=None,
    )

    with patch(
        "azpysdk.install_and_test.ParsedSetup.from_path",
        return_value=SimpleNamespace(namespace="azure.storage.blob"),
    ):
        pytest_args = check._build_pytest_args("package", args)

    assert "--cov=azure.storage.blob" in pytest_args
    assert check.get_coverage_file("package").endswith(".coverage.whl")


def test_whl_pytest_args_disable_package_coverage():
    check = whl()
    args = SimpleNamespace(
        command="whl",
        disablecov=True,
        mark_arg=None,
        pytest_args=None,
    )

    with patch("azpysdk.install_and_test.ParsedSetup.from_path") as parsed_setup:
        pytest_args = check._build_pytest_args("package", args)

    assert not any(arg.startswith("--cov=") for arg in pytest_args)
    parsed_setup.assert_not_called()


@pytest.mark.parametrize("disablecov", [False, True])
def test_whl_coverage_file_respects_disablecov(tmp_path, monkeypatch, disablecov):
    package_dir = str(tmp_path)
    source = tmp_path / "sample_module.py"
    source.write_text("answer = 42\n", encoding="utf-8")
    (tmp_path / "test_sample_module.py").write_text(
        "from sample_module import answer\n\n\ndef test_answer():\n    assert answer == 42\n",
        encoding="utf-8",
    )
    config = tmp_path / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    package = SimpleNamespace(folder=package_dir, name="sample-package", namespace="sample_module")
    args = SimpleNamespace(
        command="whl",
        isolate=False,
        disablecov=disablecov,
        pytest_args=["-p", "pytest_cov.plugin", "-c", str(config)],
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", sysconfig.get_path("scripts"), prepend=os.pathsep)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.delenv("COVERAGE_FILE", raising=False)

    check = whl()
    with patch.object(check, "get_env_defaults", return_value={}), patch.object(
        check, "get_targeted_directories", return_value=[package]
    ), patch.object(check, "get_executable", return_value=(sys.executable, package_dir)), patch.object(
        check, "install_all_requirements", return_value=0
    ), patch.object(
        check, "check_coverage", return_value=0
    ), patch(
        "azpysdk.install_and_test.ParsedSetup.from_path", return_value=package
    ):
        assert check.run(args) == 0

    if disablecov:
        assert not list(tmp_path.glob(".coverage*"))
    else:
        data = CoverageData(basename=str(tmp_path / ".coverage.whl"))
        data.read()
        assert data.lines(str(source)) == [1]
