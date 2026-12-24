import os
from pathlib import Path

import pytest

from azure.ai.ml._utils._executable_utils import find_executable_on_path, get_windows_command_interpreter


def _program(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (name + ".exe" if os.name == "nt" else name)
    path.write_bytes(b"")
    path.chmod(0o755)
    return path


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestExecutableUtils:
    def test_find_executable_ignores_working_directory(self, tmp_path: Path, monkeypatch):
        working_directory = tmp_path / "repo"
        _program(working_directory, "git")
        monkeypatch.chdir(working_directory)
        monkeypatch.setenv("PATH", str(tmp_path / "empty"))
        assert find_executable_on_path("git") is None

        installed = _program(tmp_path / "bin", "git")
        monkeypatch.setenv("PATH", str(installed.parent))
        assert Path(find_executable_on_path("git")) == installed

    def test_find_executable_ignores_relative_path_directories(self, tmp_path: Path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        _program(tmp_path, "git")
        _program(tmp_path / "tools", "git")
        installed = _program(tmp_path / "bin", "git")
        directories = ["", ".", "tools", f'"{installed.parent}"']
        if os.name == "nt":
            # Without the drive, the directory is relative to the current drive.
            directories.insert(0, os.path.splitdrive(str(tmp_path / "tools"))[1])
        monkeypatch.setenv("PATH", os.pathsep.join(directories))

        assert Path(find_executable_on_path("git")) == installed

    @pytest.mark.skipif(os.name != "nt", reason="Windows program extensions")
    def test_find_executable_uses_windows_program_extensions(self, tmp_path: Path, monkeypatch):
        (tmp_path / "git").write_bytes(b"")
        script = tmp_path / "git.cmd"
        script.write_bytes(b"")
        monkeypatch.setenv("PATH", str(tmp_path))
        monkeypatch.setenv("PATHEXT", ".EXE;.CMD")

        assert Path(find_executable_on_path("git")) == script
        assert Path(find_executable_on_path("git.cmd")) == script
        assert find_executable_on_path("git.exe") is None

    def test_windows_command_interpreter_is_absolute(self, tmp_path: Path, monkeypatch):
        comspec = str(tmp_path / "cmd.exe")
        monkeypatch.setenv("ComSpec", comspec)
        assert get_windows_command_interpreter() == comspec

        monkeypatch.setenv("ComSpec", "cmd.exe")
        monkeypatch.setenv("SystemRoot", str(tmp_path))
        assert get_windows_command_interpreter() == os.path.join(str(tmp_path), "System32", "cmd.exe")
