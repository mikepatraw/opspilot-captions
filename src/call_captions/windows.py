"""Read only visible-window process IDs, executable names and creation identities."""
import ctypes as C
from ctypes import wintypes as W
import os
import platform
import sys
from .session import Source


def supported():
    return (sys.platform == 'win32' and C.sizeof(C.c_void_p) == 8 and
            platform.machine().lower() in ('amd64', 'x86_64') and
            sys.getwindowsversion().build >= 20348)


def kernel():
    if sys.platform != 'win32':
        raise OSError('Windows x64 build 20348+ is required; no audio fallback.')
    k = C.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k.OpenProcess.restype = W.HANDLE
    k.CloseHandle.argtypes = [W.HANDLE]
    k.CloseHandle.restype = W.BOOL
    k.GetProcessTimes.argtypes = [W.HANDLE, *([C.POINTER(W.FILETIME)] * 4)]
    k.GetProcessTimes.restype = W.BOOL
    k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
    k.QueryFullProcessImageNameW.restype = W.BOOL
    return k


def identity(pid):
    k = kernel()
    handle = k.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION, never VM_READ
    if not handle:
        raise OSError('Selected process is inaccessible.')
    try:
        times = [W.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(handle, *(C.byref(t) for t in times)):
            raise OSError('Cannot bind process identity.')
        name = C.create_unicode_buffer(32768)
        size = W.DWORD(len(name))
        if not k.QueryFullProcessImageNameW(handle, 0, name, C.byref(size)):
            raise OSError('Cannot identify executable.')
        return Source(pid, (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime,
                      os.path.basename(name.value))
    finally:
        k.CloseHandle(handle)


def candidates():
    if not supported():
        raise OSError('Requires Windows x64 build 20348+ and a compatible process. No fallback.')
    user = C.WinDLL('user32', use_last_error=True)
    callback_type = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    user.EnumWindows.argtypes = [callback_type, W.LPARAM]
    user.EnumWindows.restype = W.BOOL
    user.IsWindowVisible.argtypes = [W.HWND]
    user.IsWindowVisible.restype = W.BOOL
    user.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
    user.GetWindowThreadProcessId.restype = W.DWORD
    pids = set()

    @callback_type
    def collect(hwnd, _):
        if user.IsWindowVisible(hwnd):
            pid = W.DWORD()
            user.GetWindowThreadProcessId(hwnd, C.byref(pid))
            if pid.value and pid.value != os.getpid():
                pids.add(pid.value)
        return True

    if not user.EnumWindows(collect, 0):
        raise OSError('Cannot enumerate candidate windows.')
    result = []
    for pid in sorted(pids):
        try:
            result.append(identity(pid))
        except OSError:
            continue  # Inaccessible candidates are not capturable; no privilege escalation.
    return result
