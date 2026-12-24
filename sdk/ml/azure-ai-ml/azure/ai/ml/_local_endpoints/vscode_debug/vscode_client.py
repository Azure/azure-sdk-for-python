# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
import binascii
import os
import re

from azure.ai.ml._local_endpoints.utilities.commandline_utility import run_cli_command
from azure.ai.ml._local_endpoints.vscode_debug.devcontainer_resolver import DevContainerResolver
from azure.ai.ml._utils._executable_utils import find_executable_on_path
from azure.ai.ml.exceptions import VSCodeCommandNotFound


class VSCodeClient(object):
    # pylint: disable=client-method-has-more-than-5-positional-arguments
    def create_dev_container_json(
        self,
        azureml_container,  # pylint: disable=unused-argument
        endpoint_name: str,  # pylint: disable=unused-argument
        deployment_name: str,  # pylint: disable=unused-argument
        build_directory: str,
        image_name: str,
        environment: dict,
        volumes: list,
        labels: dict,
    ) -> str:
        devcontainer = DevContainerResolver(
            image=image_name,
            environment=environment,
            mounts=volumes,  # type: ignore[arg-type]
            labels=labels,
        )
        devcontainer.write_file(build_directory)
        return str(devcontainer.local_path)

    def invoke_dev_container(self, devcontainer_path: str, app_path: str) -> None:
        hex_encoded_devcontainer_path = _encode_hex(devcontainer_path)
        # Started by name, VS Code could run from the current directory on Windows, which may hold untrusted content.
        # Like starting it by name, only use code.exe on Windows. cmd.exe would parse the folder URI for code.cmd.
        code = find_executable_on_path("code.exe" if os.name == "nt" else "code")
        if code is None:
            raise VSCodeCommandNotFound()
        command = [
            code,
            "--folder-uri",
            f"vscode-remote://dev-container+{hex_encoded_devcontainer_path}{app_path}",
        ]
        try:
            run_cli_command(command)
        except Exception as e:
            # pylint: disable=no-member
            output = e.output.decode(encoding="UTF-8")  # type: ignore[attr-defined]
            raise VSCodeCommandNotFound(output) from e


def _encode_hex(path: str):
    vscode_path = re.sub("\\s+", "", path)
    return binascii.hexlify(vscode_path.encode()).decode("ascii")
