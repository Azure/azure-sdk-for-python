# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

from os import PathLike
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple, Union

from ..._utils._path_containment import (
    SPEC_ROOT_DESCRIPTION,
    get_captured_spec_root,
    validate_local_path_in_spec_dir,
    validate_resolved_path_in_roots,
)
from ..._utils.utils import load_yaml
from ...constants._common import FILE_PREFIX, DefaultOpenEncoding
from ...entities._validation import MutableValidationResult, ValidationResultBuilder

AllowedRoots = Sequence[Tuple[str, Optional[Union[str, PathLike]]]]


class InternalEnvironment:
    # conda section
    CONDA_DEPENDENCIES = "conda_dependencies"
    CONDA_DEPENDENCIES_FILE = "conda_dependencies_file"
    PIP_REQUIREMENTS_FILE = "pip_requirements_file"
    DEFAULT_PYTHON_VERSION = "3.8.5"
    # docker section
    BUILD = "build"
    DOCKERFILE = "dockerfile"

    def __init__(
        self,
        docker: Optional[Dict] = None,
        conda: Optional[Dict] = None,
        os: Optional[str] = None,
        name: Optional[str] = None,
        version: Optional[str] = None,
        python: Optional[Dict] = None,
    ):
        self.docker = docker
        self.conda = conda
        self.os = os if os else "Linux"
        self.name = name
        self.version = version
        self.python = python
        self._docker_file_resolved = False
        # set if the environment is loaded from a spec file, dependency files are only read from inside of it
        self._spec_root = get_captured_spec_root()

    @staticmethod
    def _parse_file_path(value: str) -> str:
        return value[len(FILE_PREFIX) :] if value.startswith(FILE_PREFIX) else value

    def _validate_conda_section(
        self, base_path: Union[str, PathLike], skip_path_validation: bool
    ) -> MutableValidationResult:
        validation_result = ValidationResultBuilder.success()
        if not self.conda:
            return validation_result
        dependencies_field_names = {self.CONDA_DEPENDENCIES, self.CONDA_DEPENDENCIES_FILE, self.PIP_REQUIREMENTS_FILE}
        if len(set(self.conda) & dependencies_field_names) > 1:
            validation_result.append_warning(
                yaml_path="conda",
                message="Duplicated declaration of dependencies, will honor in the order "
                "conda_dependencies, conda_dependencies_file and pip_requirements_file.",
            )
        if self.conda.get(self.CONDA_DEPENDENCIES_FILE):
            conda_dependencies_file = self.conda[self.CONDA_DEPENDENCIES_FILE]
            if not skip_path_validation and not (Path(base_path) / conda_dependencies_file).is_file():
                validation_result.append_error(
                    yaml_path=f"conda.{self.CONDA_DEPENDENCIES_FILE}",
                    message=f"Cannot find conda dependencies file: {conda_dependencies_file!r}",
                )
        if self.conda.get(self.PIP_REQUIREMENTS_FILE):
            pip_requirements_file = self.conda[self.PIP_REQUIREMENTS_FILE]
            if not skip_path_validation and not (Path(base_path) / pip_requirements_file).is_file():
                validation_result.append_error(
                    yaml_path=f"conda.{self.PIP_REQUIREMENTS_FILE}",
                    message=f"Cannot find pip requirements file: {pip_requirements_file!r}",
                )
        return validation_result

    def _validate_docker_section(
        self, base_path: Union[str, PathLike], skip_path_validation: bool
    ) -> MutableValidationResult:
        validation_result = ValidationResultBuilder.success()
        if not self.docker:
            return validation_result
        if not self.docker.get(self.BUILD) or not self.docker[self.BUILD].get(self.DOCKERFILE):
            return validation_result
        dockerfile_file = self.docker[self.BUILD][self.DOCKERFILE]
        dockerfile_file = self._parse_file_path(dockerfile_file)
        if (
            not self._docker_file_resolved
            and not skip_path_validation
            and not (Path(base_path) / dockerfile_file).is_file()
        ):
            validation_result.append_error(
                yaml_path=f"docker.{self.BUILD}.{self.DOCKERFILE}",
                message=f"Dockerfile not exists: {dockerfile_file}",
            )
        return validation_result

    def validate(self, base_path: Union[str, PathLike], skip_path_validation: bool = False) -> MutableValidationResult:
        """Validate the environment section.

        This is a public method but won't be exposed to user given InternalEnvironment is an internal class.

        :param base_path: The base path
        :type base_path: Union[str, PathLike]
        :param skip_path_validation: Whether to skip path validation. Defaults to False
        :type skip_path_validation: bool
        :return: The validation result
        :rtype: MutableValidationResult
        """
        validation_result = ValidationResultBuilder.success()
        if self.os is not None and self.os not in {"Linux", "Windows", "linux", "windows"}:
            validation_result.append_error(
                yaml_path="os",
                message=f"Only support 'Linux' and 'Windows', but got {self.os!r}",
            )
        validation_result.merge_with(self._validate_conda_section(base_path, skip_path_validation))
        validation_result.merge_with(self._validate_docker_section(base_path, skip_path_validation))
        return validation_result

    def _get_dependency_file_paths(self) -> Dict[str, str]:
        """Get the local dependency files that are read and inlined into the environment on resolution.

        :return: A dict of field name to file path relative to the code path.
        :rtype: Dict[str, str]
        """
        file_paths = {}
        if self.conda:
            for key in (self.CONDA_DEPENDENCIES_FILE, self.PIP_REQUIREMENTS_FILE):
                if isinstance(self.conda.get(key), str):
                    file_paths[f"conda.{key}"] = self.conda[key]
        if self.docker and isinstance(self.docker.get(self.BUILD), dict):
            dockerfile = self.docker[self.BUILD].get(self.DOCKERFILE)
            # dockerfile without the file prefix is the dockerfile content
            if isinstance(dockerfile, str) and dockerfile.startswith(FILE_PREFIX):
                file_paths[f"docker.{self.BUILD}.{self.DOCKERFILE}"] = self._parse_file_path(dockerfile)
        return file_paths

    def _validate_paths_in_spec_root(self, base_path: Union[str, PathLike]) -> None:
        """Ensure dependency files resolve inside the spec root while loading the environment from a spec file.

        :param base_path: The code path that dependency files are relative to.
        :type base_path: Union[str, PathLike]
        """
        for field_name, file_path in self._get_dependency_file_paths().items():
            validate_local_path_in_spec_dir(file_path, base_path, f"environment.{field_name}", allow_remote=False)

    def _resolve_conda_section(self, base_path: Union[str, PathLike], allowed_roots: AllowedRoots) -> None:
        if not self.conda:
            return
        if self.conda.get(self.CONDA_DEPENDENCIES_FILE):
            conda_dependencies_file = Path(base_path) / self.conda[self.CONDA_DEPENDENCIES_FILE]
            validate_resolved_path_in_roots(
                conda_dependencies_file, allowed_roots, f"environment.conda.{self.CONDA_DEPENDENCIES_FILE}"
            )
            self.conda.pop(self.CONDA_DEPENDENCIES_FILE)
            self.conda[self.CONDA_DEPENDENCIES] = load_yaml(conda_dependencies_file)
            return
        if self.conda.get(self.PIP_REQUIREMENTS_FILE):
            pip_requirements_file = Path(base_path) / self.conda[self.PIP_REQUIREMENTS_FILE]
            validate_resolved_path_in_roots(
                pip_requirements_file, allowed_roots, f"environment.conda.{self.PIP_REQUIREMENTS_FILE}"
            )
            self.conda.pop(self.PIP_REQUIREMENTS_FILE)
            with open(pip_requirements_file, encoding=DefaultOpenEncoding.READ) as f:
                pip_requirements = f.read().splitlines()
                self.conda = {
                    self.CONDA_DEPENDENCIES: {
                        "name": "project_environment",
                        "dependencies": [
                            f"python={self.DEFAULT_PYTHON_VERSION}",
                            {
                                "pip": pip_requirements,
                            },
                        ],
                    }
                }
            return

    def _resolve_docker_section(self, base_path: Union[str, PathLike], allowed_roots: AllowedRoots) -> None:
        if not self.docker:
            return
        if not self.docker.get(self.BUILD) or not self.docker[self.BUILD].get(self.DOCKERFILE):
            return
        dockerfile_file = self.docker[self.BUILD][self.DOCKERFILE]
        if not dockerfile_file.startswith(FILE_PREFIX):
            return
        dockerfile_path = Path(base_path) / self._parse_file_path(dockerfile_file)
        validate_resolved_path_in_roots(
            dockerfile_path, allowed_roots, f"environment.docker.{self.BUILD}.{self.DOCKERFILE}"
        )
        with open(dockerfile_path, "r", encoding=DefaultOpenEncoding.READ) as f:
            self.docker[self.BUILD][self.DOCKERFILE] = f.read()
            self._docker_file_resolved = True
        return

    def resolve(self, base_path: Union[str, PathLike], allowed_roots: Optional[AllowedRoots] = None) -> None:
        """Read local dependency files and inline them into the environment.

        :param base_path: The code path that dependency files are relative to.
        :type base_path: Union[str, PathLike]
        :param allowed_roots: Pairs of (description, directory). Dependency files must resolve inside at least one of
            the directories, roots that are None are ignored. Defaults to the spec root if the environment is loaded
            from a spec file. Dependency files are not checked if no root is provided.
        :type allowed_roots: Optional[Sequence[Tuple[str, Optional[Union[str, PathLike]]]]]
        """
        if allowed_roots is None:
            allowed_roots = [(SPEC_ROOT_DESCRIPTION, self._spec_root)]
        self._resolve_conda_section(base_path, allowed_roots)
        self._resolve_docker_section(base_path, allowed_roots)
