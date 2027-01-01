# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

import os
from pathlib import Path
from typing import List, Optional


def _get_program_file_names(name: str) -> List[str]:
    """Get the file names that a program can have.

    :param name: The name of the program
    :type name: str
    :return: On Windows, the name with each extension in PATHEXT, unless it already has one of them. Otherwise, the
        name.
    :rtype: List[str]
    """
    if os.name != "nt":
        return [name]
    extensions = [
        extension for extension in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if extension
    ]
    if os.path.splitext(name)[1].lower() in (extension.lower() for extension in extensions):
        return [name]
    return [name + extension for extension in extensions]


def find_executable_on_path(name: str) -> Optional[str]:
    """Find a program in the absolute directories on PATH.

    On Windows, ``shutil.which`` and starting a program by name look in the current directory before PATH. A program
    with the same name in a working directory with untrusted content, such as a cloned repository, would then run
    instead of the installed one. This doesn't look in the current directory, or in relative directories on PATH. On
    Windows, directories without a drive, such as ``\\tools``, are relative to the current drive and are also skipped.

    :param name: The name of the program, such as ``git``
    :type name: str
    :return: The absolute path of the program, or None if it isn't in an absolute directory on PATH
    :rtype: Optional[str]
    """
    for directory in os.environ.get("PATH", os.defpath).split(os.pathsep):
        directory = directory.strip('"')
        if not directory or not Path(directory).is_absolute():
            continue
        for file_name in _get_program_file_names(name):
            path = os.path.join(directory, file_name)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def get_windows_command_interpreter() -> str:
    """Get the absolute path of the Windows command interpreter.

    Starting ``cmd.exe`` by name would look in the current directory before the system directory. Like
    ``subprocess``, this uses ``%ComSpec%``, or ``cmd.exe`` in the system directory if ``%ComSpec%`` isn't an absolute
    path.

    :return: The absolute path of ``cmd.exe``
    :rtype: str
    """
    comspec = os.environ.get("ComSpec", "")
    if Path(comspec).is_absolute():
        return comspec
    return os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "cmd.exe")
