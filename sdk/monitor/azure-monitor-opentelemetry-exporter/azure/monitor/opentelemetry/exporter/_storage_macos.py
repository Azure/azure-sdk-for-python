# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import ctypes
import errno
from functools import lru_cache


@lru_cache(maxsize=1)
def _acl_api() -> ctypes.CDLL:
    libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
    ptr = ctypes.c_void_p
    libc.acl_get_fd_np.argtypes = [ctypes.c_int, ctypes.c_int]
    libc.acl_get_fd_np.restype = ptr
    libc.acl_get_entry.argtypes = [ptr, ctypes.c_int, ctypes.POINTER(ptr)]
    libc.acl_get_tag_type.argtypes = [ptr, ctypes.POINTER(ctypes.c_int)]
    libc.acl_get_permset_mask_np.argtypes = [ptr, ctypes.POINTER(ctypes.c_uint64)]
    libc.acl_free.argtypes = [ptr]
    return libc


def check_directory_acl(fd: int, *, leaf: bool) -> None:
    # Darwin extended ACLs can grant rights independently of st_mode. Use the same fd as fstat/fchmod.
    libc = _acl_api()
    acl = libc.acl_get_fd_np(fd, 0x100)  # ACL_TYPE_EXTENDED
    if not acl:
        if ctypes.get_errno() == errno.ENOENT:
            return
        raise PermissionError("Could not read the retry storage access list")
    entry = ctypes.c_void_p()
    tag = ctypes.c_int()
    mask = ctypes.c_uint64()
    selector = 0  # ACL_FIRST_ENTRY
    # Directory listing, search, reading attributes/security, and synchronize cannot replace an ancestor.
    readonly = sum(1 << bit for bit in (1, 3, 7, 9, 11, 20))
    try:
        while libc.acl_get_entry(acl, selector, ctypes.byref(entry)) == 0:
            selector = -1  # ACL_NEXT_ENTRY
            if libc.acl_get_tag_type(entry, ctypes.byref(tag)) != 0:
                raise PermissionError("Could not verify a retry storage access rule")
            if tag.value == 2:  # ACL_EXTENDED_DENY
                continue
            if tag.value != 1 or libc.acl_get_permset_mask_np(entry, ctypes.byref(mask)) != 0:
                raise PermissionError("Unsupported retry storage access rule")
            if leaf or mask.value & ~readonly:
                raise PermissionError("Retry storage path has an additional access grant")
        if ctypes.get_errno() != errno.EINVAL:  # Darwin reports EINVAL at the end of an ACL.
            raise PermissionError("Could not enumerate the retry storage access list")
    finally:
        libc.acl_free(acl)
