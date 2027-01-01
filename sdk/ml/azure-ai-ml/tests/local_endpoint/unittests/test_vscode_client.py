# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from azure.ai.ml._local_endpoints.vscode_debug.vscode_client import VSCodeClient
from azure.ai.ml.exceptions import VSCodeCommandNotFound

_RUN_CLI_COMMAND = "azure.ai.ml._local_endpoints.vscode_debug.vscode_client.run_cli_command"


def _program(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    path.chmod(0o755)
    return path


@pytest.mark.unittest
class TestVSCodeClient:
    def test_invoke_dev_container_runs_code_from_path(self, tmp_path: Path, monkeypatch):
        name = "code.exe" if os.name == "nt" else "code"
        _program(tmp_path / "project" / name)
        code = _program(tmp_path / "bin" / name)
        monkeypatch.chdir(tmp_path / "project")
        monkeypatch.setenv("PATH", str(code.parent))

        with patch(_RUN_CLI_COMMAND) as run:
            VSCodeClient().invoke_dev_container(devcontainer_path="/devcontainer", app_path="/var/azureml-app/src/")

        command = run.call_args.args[0]
        assert Path(command[0]) == code
        assert command[1:] == [
            "--folder-uri",
            f"vscode-remote://dev-container+{'/devcontainer'.encode().hex()}/var/azureml-app/src/",
        ]

    def test_invoke_dev_container_does_not_run_batch_file(self, tmp_path: Path, monkeypatch):
        # cmd.exe would parse the folder URI, which has the name of the code folder.
        _program(tmp_path / "code.cmd")
        monkeypatch.setenv("PATH", str(tmp_path))

        with patch(_RUN_CLI_COMMAND) as run, pytest.raises(VSCodeCommandNotFound):
            VSCodeClient().invoke_dev_container(devcontainer_path="/devcontainer", app_path="/var/azureml-app/a&b/")
        run.assert_not_called()
