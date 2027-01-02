# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import ExitStack, closing
from pathlib import Path
import sys
from typing import Any

try:
    import ntsecuritycon
    import pywintypes
    import win32api
    import win32con
    import win32file
    import win32security
    import winerror
except ImportError:
    # pywin32 is a required dependency only on Windows.
    if sys.platform == "win32":
        raise


def open_windows_directory(chain: list[Path], handles: ExitStack, *, create: bool) -> tuple[int, ...]:
    try:
        return _open_windows_directory(chain, handles, create=create)
    except pywintypes.error as exc:
        raise OSError(f"Could not secure retry storage (Windows error {exc.winerror})") from exc


def _open_windows_directory(chain: list[Path], handles: ExitStack, *, create: bool) -> tuple[int, ...]:
    try:
        token = win32security.OpenThreadToken(win32api.GetCurrentThread(), win32con.TOKEN_QUERY, True)
    except pywintypes.error as exc:
        if exc.winerror != winerror.ERROR_NO_TOKEN:
            raise
        token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    with closing(token):
        user = win32security.GetTokenInformation(token, win32security.TokenUser)[0]
    user_sid = win32security.ConvertSidToStringSid(user)
    trusted = {
        user_sid,
        "S-1-5-18",  # Local System
        "S-1-5-32-544",  # Administrators
        "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",  # TrustedInstaller
    }
    attributes = win32security.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f"D:P(A;OICI;FA;;;{user_sid})(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)", win32security.SDDL_REVISION_1
    )
    for directory in chain:
        try:
            handle = _open_directory(directory)
        except pywintypes.error as exc:
            if not create or exc.winerror != winerror.ERROR_FILE_NOT_FOUND:
                raise
            try:
                win32file.CreateDirectory(str(directory), attributes)
            except pywintypes.error as create_error:
                if create_error.winerror != winerror.ERROR_ALREADY_EXISTS:
                    raise
            handle = _open_directory(directory)
        # Keep every component open without delete sharing until the caller finishes its file operations.
        handles.enter_context(closing(handle))
        info = win32file.GetFileInformationByHandle(handle)
        flags = info[0]
        if not flags & win32con.FILE_ATTRIBUTE_DIRECTORY or flags & win32con.FILE_ATTRIBUTE_REPARSE_POINT:
            raise PermissionError("Retry storage requires a directory without reparse points")
        security = win32security.GetSecurityInfo(
            handle,
            win32security.SE_FILE_OBJECT,
            win32security.OWNER_SECURITY_INFORMATION | win32security.DACL_SECURITY_INFORMATION,
        )
        owner = win32security.ConvertSidToStringSid(security.GetSecurityDescriptorOwner())
        acl = security.GetSecurityDescriptorDacl()
        if owner not in trusted or acl is None:
            raise PermissionError("Retry storage requires a trusted directory owner and access list")
        leaf = directory == chain[-1]
        _check_access_list(acl, trusted, leaf=leaf)
        if leaf:
            return info[4], info[8], info[9]  # Volume serial number and file index.
    raise PermissionError("Empty retry storage path")


def _check_access_list(acl: Any, trusted: set[str], *, leaf: bool) -> None:
    replace_rights = (
        win32con.DELETE
        | win32con.WRITE_DAC
        | win32con.WRITE_OWNER
        | ntsecuritycon.FILE_DELETE_CHILD
        | ntsecuritycon.FILE_WRITE_DATA
        | ntsecuritycon.FILE_WRITE_ATTRIBUTES
        | ntsecuritycon.FILE_WRITE_EA
        | win32con.GENERIC_ALL
        | win32con.GENERIC_WRITE
    )
    for index in range(acl.GetAceCount()):
        try:
            ace = acl.GetAce(index)
        except NotImplementedError as exc:
            raise PermissionError("Unsupported access rule on retry storage path") from exc
        kind, inheritance = ace[0]
        if not leaf and inheritance & win32con.INHERIT_ONLY_ACE:
            continue
        if kind == win32security.ACCESS_DENIED_ACE_TYPE:
            continue
        if kind != win32security.ACCESS_ALLOWED_ACE_TYPE:
            raise PermissionError("Unsupported access rule on retry storage path")
        sid = win32security.ConvertSidToStringSid(ace[2])
        # OWNER RIGHTS refers to the verified owner of this object.
        if sid not in trusted and sid != "S-1-3-4" and (leaf or ace[1] & replace_rights):
            raise PermissionError("Retry storage path grants unsafe access to another principal")


def _open_directory(path: Path) -> Any:
    return win32file.CreateFile(
        str(path),
        win32con.READ_CONTROL | ntsecuritycon.FILE_READ_ATTRIBUTES,
        win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE,
        None,
        win32con.OPEN_EXISTING,
        win32con.FILE_FLAG_BACKUP_SEMANTICS | win32file.FILE_FLAG_OPEN_REPARSE_POINT,
        None,
    )
