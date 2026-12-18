#!/usr/bin/env python

# --------------------------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------------------------

# Below are common methods for the devops build steps. This is the common location that will be updated with
# package targeting during release.

from argparse import Namespace
import sys
import os
from os import path
from pathlib import Path
import re
import logging
from typing import TYPE_CHECKING
from packaging.version import parse

from datetime import date
from ci_tools.functions import discover_targeted_packages
from ci_tools.parsing import ParsedSetup, get_version_py, VERSION_REGEX
from ci_tools.parsing.parse_functions import get_pyproject_dict
from ci_tools.variables import discover_repo_root
from ci_tools.logging import logger

from subprocess import run

VERSION_STRING = 'VERSION = "%s"'

_TOML_BASIC_STRING = r'"(?:\\[^\r\n]|[^"\\\r\n])*"'
_TOML_LITERAL_STRING = r"'[^'\r\n]*'"
_PROJECT_HEADER = re.compile(r"""^[ \t]*\[[ \t]*(?:project|"project"|'project')[ \t]*\][ \t]*(?=#|\r?$)""", re.M)
_TOML_VERSION_TOKENS = re.compile(
    rf"""^[ \t]*(?:version|"version"|'version')[ \t]*=[ \t]*"""
    rf"(?P<value>{_TOML_BASIC_STRING}|{_TOML_LITERAL_STRING})[ \t]*(?=#|\r?$)"
    r'|"{3}(?:\\[\s\S]|"(?!"")|[^"\\])*"{3,5}'
    r"|'{3}(?:'(?!'')|[^'])*'{3,5}"
    rf"|{_TOML_BASIC_STRING}|{_TOML_LITERAL_STRING}|#[^\r\n]*"
    r"|(?P<header>^[ \t]*\[)|(?P<opening>[\[{])|(?P<closing>[\]}])",
    re.M,
)

DEV_STATUS_REGEX = r'(classifiers\s*=\s*\[(\s)*)(["\']Development Status :: .*["\'])'

logging.getLogger().setLevel(logging.INFO)

from typing import List


def path_excluded(path, additional_excludes):
    return (
        any([excl in path for excl in additional_excludes])
        or "tests" in os.path.normpath(path).split(os.sep)
        or ParsedSetup.from_path(path).is_metapackage
    )


def get_setup_py_paths(glob_string, base_path, additional_excludes):
    setup_paths = discover_targeted_packages(glob_string, base_path)
    filtered_paths = [p for p in setup_paths if not path_excluded(p, additional_excludes)]
    return filtered_paths


def get_packages(
    args: Namespace, package_name: str = "", additional_excludes: List[str] = [], root_dir: str = None
) -> List[ParsedSetup]:
    if root_dir is None:
        root_dir = discover_repo_root()
    # This function returns list of path to setup.py and setup info like install requires, version for all packages discovered using glob.
    if args.service:
        target_dir = path.join(root_dir, "sdk", args.service)
    else:
        target_dir = root_dir

    paths = get_setup_py_paths(args.glob_string, target_dir, additional_excludes)

    # Check if package is excluded if a package name param is passed
    if package_name and not any(filter(lambda x: package_name == os.path.basename(x), paths)):
        logging.info("Package {} is excluded from version update tool".format(package_name))
        exit(0)

    packages = []
    for setup_path in paths:
        try:
            setup_info = ParsedSetup.from_path(setup_path)
            packages.append(setup_info)
        except:
            print("Error parsing {}".format(setup_path))
            raise

    return packages


class StaticVersionRewriteError(ValueError):
    pass


def _set_static_project_version(pyproject: Path, new_version: str) -> bool:
    if not pyproject.is_file():
        return False
    project = get_pyproject_dict(str(pyproject)).get("project")
    if (
        not isinstance(project, dict)
        or not isinstance(project.get("version"), str)
        or "version" in project.get("dynamic", [])
    ):
        return False

    contents = pyproject.read_bytes().decode("utf-8")
    spans = []
    in_project = False
    depth = 0
    # Skip strings and comments, and only recognize table headers outside arrays and inline tables.
    for token in _TOML_VERSION_TOKENS.finditer(contents):
        if token["header"]:
            if depth == 0:
                in_project = _PROJECT_HEADER.match(contents, token.start()) is not None
            depth += 1
        elif token["opening"]:
            depth += 1
        elif token["closing"]:
            depth -= 1
        elif depth == 0 and in_project and token["value"]:
            spans.append(token.span("value"))

    if len(spans) != 1:
        raise StaticVersionRewriteError(
            f"{pyproject}: expected exactly one single-line [project].version assignment, found {len(spans)}"
        )
    start, end = spans[0]
    pyproject.write_bytes((contents[: start + 1] + new_version + contents[end - 1 :]).encode("utf-8"))
    return True


def set_version_py(setup_path: str, new_version: str, *, update_static_version: bool = True) -> None:
    """Update the package version in Python and any static [project] metadata."""
    version_py_location = get_version_py(setup_path)
    updated_static_version = update_static_version and _set_static_project_version(
        Path(setup_path).with_name("pyproject.toml"), new_version
    )

    if not version_py_location:
        if updated_static_version:
            return
        if "nspkg" in setup_path:
            logger.warning(f"No version.py file found in {setup_path}. This is expected for nspkg packages.")
            return
        logger.error(f"No version.py file found in {setup_path}")
        sys.exit(1)

    version_contents = ""
    with open(version_py_location, "r") as version_py_file:
        version_contents = version_py_file.read()

    with open(version_py_location, "w") as version_py_file:
        replaced_version_contents = re.sub(
            VERSION_REGEX,
            VERSION_STRING % new_version,
            version_contents,
            flags=re.MULTILINE,
        )

        version_py_file.write(replaced_version_contents)


# Get classification for PyPI (https://pypi.org/classifiers/)
def get_classification(version):
    parsed_version = parse(version)
    if not parsed_version.is_prerelease:
        return "Development Status :: 5 - Production/Stable"
    else:
        return "Development Status :: 4 - Beta"


def set_dev_classifier(setup_path, version):
    classification = get_classification(version)

    setup_contents = ""
    with open(setup_path, "r+") as setup_py_file:
        setup_contents = setup_py_file.read()

        # Reset position and truncate the file for new contents
        setup_py_file.seek(0)
        setup_py_file.truncate()

        replaced_setup_contents = re.sub(DEV_STATUS_REGEX, '\g<1>"{}"'.format(classification), setup_contents)

        setup_py_file.write(replaced_setup_contents)


def update_change_log(
    setup_py_location,
    version,
    service,
    package,
    is_unreleased,
    replace_latest_entry_title,
    release_date=None,
    root_dir=None,
):
    if root_dir is None:
        root_dir = discover_repo_root()

    script = os.path.join(root_dir, "eng", "common", "scripts", "Update-ChangeLog.ps1")
    pkg_root = os.path.abspath(os.path.join(setup_py_location, ".."))
    changelog_path = os.path.join(pkg_root, "CHANGELOG.md")
    commands = [
        "pwsh",
        script,
        "--Version",
        version,
        "--ServiceDirectory",
        service,
        "--PackageName",
        package,
        "--Unreleased:${}".format(is_unreleased),
        "--ReplaceLatestEntryTitle:${}".format(replace_latest_entry_title),
        "--ChangelogPath:{}".format(changelog_path),
    ]
    if release_date is not None:
        commands.append("--ReleaseDate:{}".format(release_date))

    # Run script to update change log
    run(commands, cwd=pkg_root)
