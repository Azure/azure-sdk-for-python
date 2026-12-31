import os
import shutil
import re
import json
from tempfile import mkdtemp

import pytest
import tomli_w
from packaging.requirements import Requirement

from ci_tools import functions
from ci_tools.parsing import ParsedSetup
from ci_tools.parsing.parse_functions import get_pyproject_dict, get_version_py
from ci_tools.versioning.version_set_dev import set_dev_version
from ci_tools.versioning.version_shared import get_classification, DEV_STATUS_REGEX, set_version_py

integration_folder = os.path.join(os.path.dirname(__file__), "integration")
setup_folder = os.path.join(integration_folder, "scenarios", "setup_py_project_def")
pyproject_folder = os.path.join(integration_folder, "scenarios", "pyproject_project_def")
pyproject_beta_folder = os.path.join(integration_folder, "scenarios", "pyproject_project_def_beta")


def create_temp_directory_from_template(input_directory: str) -> str:
    """
    Create a temporary directory from a template directory.

    Args:
        input_directory (str): The path to the input directory to copy.

    Returns:
        str: The path to the newly created temporary directory.
    """
    temp_dir = mkdtemp()
    shutil.copytree(input_directory, temp_dir, dirs_exist_ok=True)
    return temp_dir


def test_replace_regex_version():
    pyproject_content = """
classifiers = [
    "Development Status :: 5 - Production/Stable",
    "Programming Language :: Python",
    "Programming Language :: Python :: 3 :: Only",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.8",
    "Programming Language :: Python :: 3.9",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "License :: OSI Approved :: MIT License"
    ]
"""

    content_after = re.sub(DEV_STATUS_REGEX, '\g<1>"{}"'.format("Development Status :: 4 - Beta"), pyproject_content)
    assert content_after != pyproject_content
    assert content_after.count("Development Status :: 4 - Beta") == 1


def test_classification_decision():
    inputVersionProduction = "1.0.0"
    inputVersionBeta = "1.0.0b1"
    inputVersionAlpha = "1.0.0a20250813001"

    decisionProduction = get_classification(inputVersionProduction)
    decisionBeta = get_classification(inputVersionBeta)
    decisionAlpha = get_classification(inputVersionAlpha)

    assert decisionProduction == "Development Status :: 5 - Production/Stable"
    assert decisionBeta == "Development Status :: 4 - Beta"
    assert decisionAlpha == "Development Status :: 4 - Beta"


@pytest.mark.parametrize("input_folder", [pyproject_folder, pyproject_beta_folder])
def test_set_dev_version_on_pyproject(input_folder):
    # Create a temp directory from the pyproject template
    temp_dir = create_temp_directory_from_template(input_folder)
    # Parse the setup for the project in the temp directory
    parsed = ParsedSetup.from_path(temp_dir)
    # Apply dev version with build id
    set_dev_version([parsed], "20250813001")
    # Re-parse after version update
    parsed_after = ParsedSetup.from_path(temp_dir)
    # Expect version to have 'a' suffix with zero-padded build id
    assert parsed_after.version == "0.0.1a20250813001"
    assert "Development Status :: 4 - Beta" in parsed_after.classifiers


def test_set_dev_version_updates_static_project_and_runtime(tmp_path):
    shutil.copytree(pyproject_beta_folder, tmp_path, dirs_exist_ok=True)
    project = tmp_path / "pyproject.toml"
    config = get_pyproject_dict(str(project))
    del config["project"]["dynamic"]
    del config["tool"]["setuptools"]["dynamic"]
    config["project"]["version"] = "0.0.1b1"
    config["project"]["dependencies"] = []
    project.write_text(tomli_w.dumps(config), encoding="utf-8")
    parsed = ParsedSetup.from_path(str(tmp_path))
    set_dev_version([parsed], "20250813001")
    assert get_pyproject_dict(str(project))["project"]["version"] == "0.0.1a20250813001"
    with open(get_version_py(str(project)), encoding="utf-8") as runtime:
        assert 'VERSION = "0.0.1a20250813001"' in runtime.read()


def test_release_update_preserves_other_versions_and_comments(tmp_path):
    shutil.copytree(pyproject_beta_folder, tmp_path, dirs_exist_ok=True)
    project = tmp_path / "pyproject.toml"
    contents = """[tool.example]
version = "5.0.0b1"

[project]
name = "azure-keyvault-keys"
version = '5.0.0b1'  # planned release
"""
    project.write_text(contents, encoding="utf-8")
    set_version_py(str(project), "5.0.0b2")
    assert project.read_text(encoding="utf-8") == contents.replace("'5.0.0b1'", "'5.0.0b2'")
    with open(get_version_py(str(project)), encoding="utf-8") as runtime:
        assert 'VERSION = "5.0.0b2"' in runtime.read()


def test_set_dev_version_on_setup():
    # Create a temp directory from the setup template
    temp_dir = create_temp_directory_from_template(setup_folder)
    # Parse the setup for the project in the temp directory
    parsed = ParsedSetup.from_path(temp_dir)
    # Apply dev version with build id
    set_dev_version([parsed], "20250813001")
    # Re-parse after version update
    parsed_after = ParsedSetup.from_path(temp_dir)
    # Expect version to have 'a' suffix with zero-padded build id
    assert parsed_after.version == "1.0.0a20250813001"
    assert "Development Status :: 4 - Beta" in parsed_after.classifiers


@pytest.mark.parametrize("filename", ["setup.py", "pyproject.toml"])
@pytest.mark.parametrize(
    "requirement",
    [
        "azure-ai-agentserver-core>=2.3.0b2,<3.0.0",
        "azure-ai-agentserver-core<3.0.0,>=2.3.0b2",
        "azure-ai-agentserver-core >= 2.3.0b2, < 3.0.0",
    ],
)
@pytest.mark.parametrize("is_dev_build, available_on_pypi", [(False, False), (True, True), (False, True)])
def test_process_requires_updates_original_requirement_text(
    tmp_path, monkeypatch, filename, requirement, is_dev_build, available_on_pypi
):
    dependencies = json.dumps([requirement, "requests>=2.0.0"])
    if filename == "pyproject.toml":
        contents = f'[project]\nname = "test-package"\nversion = "1.0.0"\ndependencies = {dependencies}\n'
    else:
        contents = (
            "from setuptools import setup\n"
            f'setup(name="test-package", version="1.0.0", install_requires={dependencies})\n'
        )
    path = tmp_path / filename
    path.write_text(contents, encoding="utf-8")
    monkeypatch.setattr(functions, "is_required_version_on_pypi", lambda *args: available_on_pypi)
    monkeypatch.setattr(functions, "get_version_from_repo", lambda *args: "2.3.0b3")
    monkeypatch.setattr(functions, "get_base_version", lambda *args: "2.3.0")

    functions.process_requires(str(path), is_dev_build=is_dev_build)

    replacement = "azure-ai-agentserver-core<3.0.0,>=2.3.0a1,<2.3.0b0"
    should_update = is_dev_build or not available_on_pypi
    expected = contents.replace(requirement, replacement) if should_update else contents
    assert path.read_text(encoding="utf-8") == expected
    requirements = [Requirement(value) for value in ParsedSetup.from_path(str(path)).requires]
    core = next(value for value in requirements if value.name == "azure-ai-agentserver-core")
    assert core.specifier.contains("2.3.0a20261029003", prereleases=True) is should_update
    assert core.specifier.contains("2.3.0b2", prereleases=True) is not should_update
