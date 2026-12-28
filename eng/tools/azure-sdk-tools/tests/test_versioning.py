import os
import shutil
import re
import json
from tempfile import mkdtemp

import pytest
from packaging.requirements import Requirement

from ci_tools import functions
from ci_tools.parsing import ParsedSetup
from ci_tools.versioning.version_set_dev import set_dev_version
from ci_tools.versioning.version_shared import (
    DEV_STATUS_REGEX,
    StaticVersionRewriteError,
    get_classification,
    set_version_py,
)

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


@pytest.mark.parametrize("quote", [b"'", b'"'])
def test_set_static_pyproject_version_preserves_bytes(tmp_path, quote):
    pyproject = tmp_path / "pyproject.toml"
    version_line = b"\tversion\t =  " + quote + b"1.2.3" + quote + b"\t# release version"
    original = (
        b"[tool.foo]\r\nversion = '1.2.3'\n"
        b"description = '''\r\n[project]\r\nversion = '1.2.3' # inside a literal\r\n'''\r\n"
        b"[ project ] # metadata\r\nname = 'demo'\r\ndependencies = [\r\n]\r\n"
        b'description = """\r\n[tool.fake]\r\nversion = "1.2.3"\r\n"""\r\n'
        + version_line
        + b"\r\n[project.optional-dependencies]\r\nversion = ['demo-extra']"
    )
    pyproject.write_bytes(original)

    set_version_py(str(pyproject), "1.2.3a20261208001")

    assert pyproject.read_bytes() == original.replace(
        version_line, version_line.replace(b"1.2.3", b"1.2.3a20261208001")
    )
    assert ParsedSetup.from_path(str(pyproject)).version == "1.2.3a20261208001"


@pytest.mark.parametrize(
    "project_version",
    [b'dynamic = ["version"]\r\n', b"", b'version = "1.2.3"\r\ndynamic = ["version"]\r\n'],
)
def test_set_version_py_leaves_nonstatic_pyproject_unchanged(tmp_path, project_version):
    pyproject = tmp_path / "pyproject.toml"
    original = b"[project]\r\nname = 'demo'\r\n" + project_version + b"[tool.foo]\r\nversion = '1.2.3'\r\n"
    pyproject.write_bytes(original)
    version_file = tmp_path / "version.py"
    version_file.write_text('VERSION = "1.2.3"\n', encoding="utf-8")

    set_version_py(str(pyproject), "1.2.4")

    assert pyproject.read_bytes() == original
    assert version_file.read_text(encoding="utf-8") == 'VERSION = "1.2.4"\n'


def test_set_static_pyproject_version_also_updates_python(tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_bytes(b'[project]\nname = "demo"\ndependencies = []\nversion = "1.2.3"\n')
    version_file = tmp_path / "_version.py"
    version_file.write_text('VERSION = "1.2.2"\n', encoding="utf-8")

    set_version_py(str(pyproject), "1.2.4")

    assert ParsedSetup.from_path(str(pyproject)).version == "1.2.4"
    assert version_file.read_text(encoding="utf-8") == 'VERSION = "1.2.4"\n'


def test_set_dev_version_fails_if_static_assignment_cannot_be_rewritten(tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    original = b'project.name = "demo"\nproject.dependencies = []\nproject.version = "1.2.3"\n'
    pyproject.write_bytes(original)
    version_file = tmp_path / "_version.py"
    version_file.write_text('VERSION = "1.2.3"\n', encoding="utf-8")
    parsed = ParsedSetup.from_path(str(pyproject))

    with pytest.raises(StaticVersionRewriteError, match=r"expected exactly one single-line \[project\]\.version"):
        set_dev_version([parsed], "20261208001")

    assert pyproject.read_bytes() == original
    assert version_file.read_text(encoding="utf-8") == 'VERSION = "1.2.3"\n'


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
