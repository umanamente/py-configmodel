"""Preserve owner and DACL on Windows files that support persistent ACLs.

This checks discretionary permissions, not audit rules or alternate streams.
"""
import _winapi
import ctypes
import msvcrt
import os
import secrets
import sys
from ctypes import POINTER, byref
from ctypes.wintypes import BOOL, DWORD, LPCWSTR, LPVOID, WORD

if sys.platform != "win32":
    raise ImportError("Windows file permissions require Win32")

_api = ctypes.WinDLL("advapi32", use_last_error=True)
_api.GetFileSecurityW.argtypes = [LPCWSTR, DWORD, LPVOID, DWORD, POINTER(DWORD)]
_api.GetFileSecurityW.restype = BOOL
_api.GetSecurityDescriptorDacl.argtypes = [
    LPVOID, POINTER(BOOL), POINTER(LPVOID), POINTER(BOOL),
]
_api.GetSecurityDescriptorDacl.restype = BOOL
_api.GetSecurityDescriptorControl.argtypes = [LPVOID, POINTER(WORD), POINTER(DWORD)]
_api.GetSecurityDescriptorControl.restype = BOOL
_api.SetNamedSecurityInfoW.argtypes = [
    LPCWSTR, DWORD, DWORD, LPVOID, LPVOID, LPVOID, LPVOID,
]
_api.SetNamedSecurityInfoW.restype = DWORD

_OWNER = 1
_DACL = 4
_SE_FILE_OBJECT = 1
_SE_DACL_PROTECTED = 0x1000
_PROTECTED_DACL = 0x80000000
_UNPROTECTED_DACL = 0x20000000


def exclusive_temp(filename, encoding):
    """Prevent readers opening the temporary file before its DACL is applied."""
    name = os.path.join(os.path.dirname(filename), f".configmodel-{secrets.token_hex(12)}.tmp")
    created = False

    def opener(path, flags):
        nonlocal created
        # Share mode zero, CREATE_NEW, FILE_ATTRIBUTE_NORMAL.
        handle = _winapi.CreateFile(path, _winapi.GENERIC_WRITE, 0, 0, 1, 0x80, 0)
        created = True
        try:
            return msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
        except BaseException:
            _winapi.CloseHandle(handle)
            raise

    try:
        return open(name, "x", encoding=encoding, opener=opener)
    except BaseException:
        if created:
            os.unlink(name)
        raise


def _descriptor(path):
    size = DWORD()
    flags = _OWNER | _DACL
    _api.GetFileSecurityW(path, flags, None, 0, byref(size))
    if ctypes.get_last_error() != 122:  # ERROR_INSUFFICIENT_BUFFER
        raise ctypes.WinError(ctypes.get_last_error())
    data = ctypes.create_string_buffer(size.value)
    if not _api.GetFileSecurityW(path, flags, data, len(data), byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    return data


def copy_dacl(source, target):
    """Copy explicit and inherited permissions, verifying the result before use."""
    # os.access on Windows checks the read-only attribute, not write access
    # under the DACL. Test access without truncating or modifying the source.
    open(source, "r+b").close()
    descriptor = _descriptor(source)
    if _descriptor(target).raw == descriptor.raw:
        return
    control, present, acl = WORD(), BOOL(), LPVOID()
    if not _api.GetSecurityDescriptorControl(descriptor, byref(control), byref(DWORD())):
        raise ctypes.WinError(ctypes.get_last_error())
    if not _api.GetSecurityDescriptorDacl(descriptor, byref(present), byref(acl), byref(BOOL())):
        raise ctypes.WinError(ctypes.get_last_error())
    if not present or not acl:
        raise PermissionError("Cannot copy an absent or null DACL")
    protected = bool(control.value & _SE_DACL_PROTECTED)
    flags = _DACL | (_PROTECTED_DACL if protected else _UNPROTECTED_DACL)
    error = _api.SetNamedSecurityInfoW(target, _SE_FILE_OBJECT, flags, None, None, acl, None)
    if error:
        raise ctypes.WinError(error)
    if _descriptor(target).raw != descriptor.raw:
        raise PermissionError("Cannot preserve file owner and DACL")
