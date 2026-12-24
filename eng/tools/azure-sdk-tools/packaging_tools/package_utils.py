import re
import sys
import os
import json
from packaging.version import Version
import ast
import shutil
from importlib.util import find_spec

try:
    # py 311 adds this library natively
    import tomllib as toml
except:
    # otherwise fall back to pypi package tomli
    import tomli as toml
import tomli_w as tomlw
from typing import Optional, Tuple, Any, List
from pathlib import Path
import logging
from subprocess import check_call, CalledProcessError, getoutput, run, PIPE, STDOUT
from .generate_utils import return_origin_path
from . import build_packaging
from .change_log import main as change_log_main

_LOGGER = logging.getLogger(__name__)

PREVIEW_API_STABLE_VERSION_WARNING = (
    "WARNING: Stable SDK version {sdk_version} is used with preview API version {api_version}. "
    "If this is expected, delete this line; otherwise, check this PR."
)
PREVIEW_API_STABLE_VERSION_WARNING_PREFIX = "WARNING: Stable SDK version "


# prefolder: "sdk/compute"; name: "azure-mgmt-compute"
def create_package(prefolder, name):
    absdirpath = Path(prefolder, name).absolute()
    check_call([sys.executable, "-m", "build"], cwd=absdirpath)


@return_origin_path
def change_log_new(package_folder: str, lastest_pypi_version: bool, *, raise_on_error: bool = False) -> str:
    os.chdir(package_folder)
    if raise_on_error:
        command = [sys.executable, "-m", "azpysdk.main", "breaking", ".", "--changelog", "--use-apistub"]
        if lastest_pypi_version:
            command.append("--latest-pypi-version")
        _LOGGER.info(f"Run breaking change detector with command: {command}")
        completed = run(command, stdout=PIPE, stderr=STDOUT, text=True)
        _LOGGER.info(f"Breaking change detector output (exit {completed.returncode}): {completed.stdout}")
        completed.check_returncode()
        output = completed.stdout
    else:
        cmd = "azpysdk breaking . --changelog --use-apistub "
        if lastest_pypi_version:
            cmd += " --latest-pypi-version"
        try:
            _LOGGER.info(f"Run breaking change detector with command: {cmd}")
            output = getoutput(cmd)
        except CalledProcessError as e:
            _LOGGER.warning(f"Error ocurred when call breaking change detector: {e.output.decode('utf-8')}")
            raise e
        _LOGGER.info(f"Breaking change detector output: {output}")
    result = [l for l in output.split("\n")]
    try:
        begin = result.index("===== changelog start =====")
        end = result.index("===== changelog end =====")
        if raise_on_error and end <= begin:
            raise ValueError("Changelog completion markers are out of order")
    except ValueError:
        raise Exception("\n".join(result))
    return "\n".join(result[begin + 1 : end]).strip()


def get_version_info(
    package_name: str, tag_is_stable: bool = False, *, raise_on_error: bool = False
) -> Tuple[str, str]:
    from pypi_tools.pypi import PyPIClient

    SDK_VERSIONS_WITH_CHANGELOG_ISSUE = {}
    SKIP_SDK_VERSIONS = {"azure-mgmt-datatransfer": "1.0.0b1"}  # could be removed after new SDK version released

    try:
        client = PyPIClient(force_pypi=True)
        versions = (
            client.get_ordered_versions(package_name, strict=True)
            if raise_on_error
            else client.get_ordered_versions(package_name)
        )
        # Ignore 0.0.0 placeholder releases, including prereleases like 0.0.0b1 via base_version.
        ordered_versions = [
            v for v in versions if v.base_version != "0.0.0" and str(v) != SKIP_SDK_VERSIONS.get(package_name)
        ]
        if not ordered_versions:
            return "", ""
        last_release = ordered_versions[-1]
        stable_releases = [x for x in ordered_versions if not x.is_prerelease]
        last_stable_version = str(stable_releases[-1] if stable_releases else "")
        if tag_is_stable:
            last_version = last_stable_version if last_stable_version else str(last_release)
        else:
            last_version = str(last_release)

        # temporary logic to always get latest version from pypi for specific packages whose latest stable version
        # is not updated for a long time and has some issue in changelog generation.
        # This is a workaround before we have a better solution to determine the version for changelog generation.
        if package_name in SDK_VERSIONS_WITH_CHANGELOG_ISSUE and (
            last_version == SDK_VERSIONS_WITH_CHANGELOG_ISSUE[package_name]
            or last_stable_version == SDK_VERSIONS_WITH_CHANGELOG_ISSUE[package_name]
        ):
            _LOGGER.info(
                f"Package {package_name} has changelog generation issue with version {last_version}, fallback to get latest version from pypi"
            )
            last_version = str(last_release)
            last_stable_version = ""

    except Exception as e:
        if raise_on_error:
            raise
        _LOGGER.warning(f"Failed to get version info from PyPI for {package_name}: {e}")
        last_version = ""
        last_stable_version = ""

    return last_version, last_stable_version


def change_log_generate(
    package_name,
    last_version,
    tag_is_stable: bool = False,
    *,
    last_stable_release: Optional[str] = None,
    prefolder: Optional[str] = None,
    raise_on_error: bool = False,
):
    """
    For first release, will return a default changelog content "### Other Changes\n\n  - Initial version".
    """

    if not last_version:
        return "### Other Changes\n\n  - Initial version"

    # try new changelog tool
    primary_error = None
    if prefolder:
        try:
            options = {"raise_on_error": True} if raise_on_error else {}
            return change_log_new(
                str(Path(prefolder) / package_name), not (last_stable_release and tag_is_stable), **options
            )
        except Exception as e:
            primary_error = e
            _LOGGER.warning(f"Failed to generate changelog with breaking_change_detector: {e}", exc_info=raise_on_error)

    # fallback to old changelog tool
    _LOGGER.info("Fallback to old changelog tool")
    try:
        module_name = package_name.replace("-", ".")
        if find_spec(module_name) is None and prefolder:
            _LOGGER.info(f"Module {module_name} not found, try to install it first.")
            try:
                check_call([sys.executable, "-m", "pip", "install", "-e", "."], cwd=Path(prefolder) / package_name)
            except CalledProcessError as e:
                if raise_on_error:
                    raise
                _LOGGER.warning(f"Failed to install {package_name}: {e}")

        return change_log_main(f"{package_name}:pypi", f"{package_name}:latest", tag_is_stable)
    except Exception as e:
        if raise_on_error and primary_error is not None:
            raise e from primary_error
        raise


def extract_breaking_change(changelog):
    log = changelog.split("\n")
    breaking_change = []
    idx = -1
    try:
        idx = log.index("### Breaking Changes")
    except ValueError:
        pass
    if idx > -1:
        for i in range(idx + 1, len(log)):
            if log[i].find("###") > -1:
                break
            if log[i]:
                breaking_change.append(log[i])
    return sorted([x.replace("  - ", "") for x in breaking_change])


def modify_file(file_path: str, func: Any):
    with open(file_path, "r") as file_in:
        content = file_in.readlines()
    func(content)
    with open(file_path, "w") as file_out:
        file_out.writelines(content)


class CheckFile:

    def __init__(self, package_path: Path):
        self.package_path = package_path.resolve()
        self.package_name = package_path.name
        self.package_name_last_part = self.package_name.split("-", 2)[-1]

    @property
    def pprint_name(self) -> str:
        return " ".join([word.capitalize() for word in self.package_name_last_part.split("-")])

    @property
    def extract_client_title_from_init(self) -> str:
        """
        Extract the client title from a package's __init__.py file.

        Returns:
            str: The client title if found, empty string otherwise
        """
        init_file = self.package_path / self.package_name.replace("-", "/") / "__init__.py"
        try:
            with open(init_file, "r") as f:
                content = f.read()
            tree = ast.parse(content)
            # Look for __all__ assignment
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign):
                    # Check if any target is __all__
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id == "__all__" and isinstance(node.value, ast.List):
                            # Extract the value
                            for elt in node.value.elts:
                                if isinstance(elt, ast.Constant) and elt.value.endswith("Client"):
                                    return elt.value
        except Exception as e:
            _LOGGER.info(f"Failed to extract title from {init_file}: {e}")

        return ""

    def version_from_changelog(self) -> str:
        changelog_file = self.package_path / "CHANGELOG.md"
        if not changelog_file.exists():
            _LOGGER.info(f"{changelog_file} does not exist.")
            return ""

        try:
            with open(changelog_file, "r") as f:
                for line in f:
                    # use regex to extract version "1.2.3" from lines like "## 1.2.3 (2024-01-01)" or
                    # "1.2.3b1" from "## 1.2.3b1 (2025-01-01)"
                    match = re.match(r"## (\d+\.\d+\.\d+(?:b\d+)?)\s+\((\d{4}-\d{2}-\d{2})\)", line)
                    if match:
                        return match.group(1)
        except Exception as e:
            _LOGGER.info(f"Failed to extract version from {changelog_file}: {e}")

        return ""

    # Use the template to update readme and setup by packaging_tools
    @return_origin_path
    def check_file_with_packaging_tool(self):

        os.chdir(self.package_path.parent)
        title = self.extract_client_title_from_init

        if not title:
            _LOGGER.info(f"Can not find the title for {self.package_name}")

        # add `title` and update `is_stable` in pyproject.toml
        pyproject_toml = Path(self.package_name) / "pyproject.toml"

        version = self.version_from_changelog()
        if not version:
            _LOGGER.info(f"Can not find the version from CHANGELOG.md for {self.package_name}")

        is_stable = "b" not in version
        if pyproject_toml.exists():
            with open(pyproject_toml, "rb") as fd:
                toml_data = toml.load(fd)
            if "packaging" not in toml_data:
                toml_data["packaging"] = {}
            if title:
                toml_data["packaging"]["title"] = title
            toml_data["packaging"]["is_stable"] = is_stable
            with open(pyproject_toml, "wb") as fd:
                tomlw.dump(toml_data, fd)
            _LOGGER.info(f"Update {pyproject_toml} successfully")
        else:
            _LOGGER.info(f"{os.getcwd()}/{pyproject_toml} does not exist")

        build_packaging(
            output_folder=".",
            packages=[self.package_name],
            build_conf=True,
            template_names=["README.md", "__init__.py"],
        )
        _LOGGER.info("packaging_tools --build-conf successfully")

        if pyproject_toml.exists():
            stable_classifier = "Development Status :: 5 - Production/Stable"
            beta_classifier = "Development Status :: 4 - Beta"

            def edit_file(content: List[str]):
                for i in range(0, len(content)):
                    if "Development Status" in content[i]:
                        if is_stable and beta_classifier in content[i]:
                            content[i] = content[i].replace(beta_classifier, stable_classifier)
                            _LOGGER.info(f"Replace '{beta_classifier}' with '{stable_classifier}' in {pyproject_toml}")
                        if (not is_stable) and stable_classifier in content[i]:
                            content[i] = content[i].replace(stable_classifier, beta_classifier)
                            _LOGGER.info(f"Replace '{stable_classifier}' with '{beta_classifier}' in {pyproject_toml}")
                        break

            modify_file(str(pyproject_toml), edit_file)
            _LOGGER.info(f"Check {pyproject_toml} for classifiers successfully")

    def check_pprint_name(self):

        def edit_file_for_pprint_name(content: List[str]):
            for i in range(0, len(content)):
                content[i] = content[i].replace("MyService", self.pprint_name)

        for file in os.listdir(str(self.package_path)):
            file_path = str(self.package_path / file)
            if os.path.isfile(file_path):
                modify_file(file_path, edit_file_for_pprint_name)
        _LOGGER.info(f' replace "MyService" with "{self.pprint_name}" successfully ')

    def check_sdk_readme(self):
        sdk_readme = str(Path(self.package_path) / "README.md")

        def edit_sdk_readme(content: List[str]):
            for i in range(0, len(content)):
                if content[i].find("MyService") > 0:
                    content[i] = content[i].replace("MyService", self.pprint_name)

        modify_file(sdk_readme, edit_sdk_readme)

    def check_dev_requirement(self):
        file = self.package_path / "dev_requirements.txt"
        content = ["-e ../../../eng/tools/azure-sdk-tools\n", "-e ../../identity/azure-identity\naiohttp\n"]
        if not file.exists():
            with open(file, "w") as file_out:
                file_out.writelines(content)

    @return_origin_path
    def check_pyproject_toml(self):
        os.chdir(self.package_path)
        # Configure and ensure pyproject.toml exists with required settings
        toml_path = Path("pyproject.toml")

        # Default configurations to enforce
        default_configs = {
            "breaking": "false",
            "pyright": "false",
            "mypy": "false",
        }

        # Load existing TOML or create new structure
        if toml_path.exists():
            try:
                with open(toml_path, "rb") as file:
                    toml_data = toml.load(file)
            except Exception as e:
                _LOGGER.warning(f"Error parsing pyproject.toml: {e}, creating new one")
                toml_data = {}
        else:
            toml_data = {}

        # Ensure [tool.azure-sdk-build] section exists
        if "tool" not in toml_data:
            toml_data["tool"] = {}

        if "azure-sdk-build" not in toml_data["tool"]:
            toml_data["tool"]["azure-sdk-build"] = {}

        # Update configurations
        azure_sdk_build = toml_data["tool"]["azure-sdk-build"]

        for key, value in default_configs.items():
            if key not in azure_sdk_build:
                _LOGGER.info(f"Adding {key} = {value} to pyproject.toml")
                if isinstance(value, str):
                    if value.lower() == "true":
                        azure_sdk_build[key] = True
                    elif value.lower() == "false":
                        azure_sdk_build[key] = False
                    else:
                        azure_sdk_build[key] = value
                else:
                    azure_sdk_build[key] = value
        # Write back to file
        with open(toml_path, "wb") as file:
            tomlw.dump(toml_data, file)

        _LOGGER.info("Updated pyproject.toml with required azure-sdk-build configurations")

    def check_preview_api_version(self):
        metadata_path = self.package_path / "_metadata.json"
        if not metadata_path.exists():
            return

        try:
            with open(metadata_path, "r") as file:
                metadata = json.load(file)
        except Exception as e:
            _LOGGER.info(f"Failed to parse {metadata_path}: {e}")
            return

        api_versions = []
        api_version = metadata.get("apiVersion")
        if isinstance(api_version, str):
            api_versions.append(api_version)

        api_versions_map = metadata.get("apiVersions")
        if isinstance(api_versions_map, dict):
            api_versions.extend(str(value) for value in api_versions_map.values())

        preview_api_version = next((version for version in api_versions if "preview" in version.lower()), "")
        if not preview_api_version:
            return

        version_files = list((self.package_path / "azure" / "mgmt").glob("**/_version.py"))
        if not version_files:
            _LOGGER.info(f"Can not find _version.py under {self.package_path / 'azure' / 'mgmt'}")
            return

        try:
            with open(version_files[0], "r") as file:
                tree = ast.parse(file.read())
        except Exception as e:
            _LOGGER.info(f"Failed to parse {version_files[0]}: {e}")
            return

        sdk_version = ""
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "VERSION" and isinstance(node.value, ast.Constant):
                        sdk_version = str(node.value.value)
                        break

        if not sdk_version or "b" in sdk_version.lower():
            return

        warning = PREVIEW_API_STABLE_VERSION_WARNING.format(
            sdk_version=sdk_version,
            api_version=preview_api_version,
        )

        changelog_path = self.package_path / "CHANGELOG.md"
        if not changelog_path.exists():
            _LOGGER.info(f"{changelog_path} does not exist.")
            return

        def add_warning_to_changelog(content: List[str]):
            if any(line.startswith(PREVIEW_API_STABLE_VERSION_WARNING_PREFIX) for line in content):
                return
            for i, line in enumerate(content):
                if re.match(r"^## \d+\.\d+\.\d+(?:b\d+)?\s+\(", line):
                    insert_at = i + 1
                    if insert_at < len(content) and not content[insert_at].strip():
                        insert_at += 1
                    content.insert(insert_at, f"{warning}\n\n")
                    _LOGGER.warning(
                        f"Added preview API/stable SDK version warning to {changelog_path} for SDK version {sdk_version}"
                    )
                    break

        modify_file(str(changelog_path), add_warning_to_changelog)

    def run(self):
        self.check_file_with_packaging_tool()
        self.check_pprint_name()
        self.check_sdk_readme()
        self.check_dev_requirement()
        self.check_pyproject_toml()
        self.check_preview_api_version()


def check_file(package_path: Path):
    client = CheckFile(package_path)
    client.run()
