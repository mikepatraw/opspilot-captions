"""Own only this caption worker and its descendants; no app-target termination."""
import ctypes as C
from ctypes import wintypes as W
import time


class Limits(C.Structure):
    _fields_ = [('process_time', C.c_int64), ('job_time', C.c_int64),
                ('flags', C.c_uint32), ('min_working_set', C.c_size_t),
                ('max_working_set', C.c_size_t), ('active_limit', C.c_uint32),
                ('affinity', C.c_size_t), ('priority', C.c_uint32), ('scheduling', C.c_uint32)]


class ExtendedLimits(C.Structure):
    _fields_ = [('basic', Limits), ('io_counters', C.c_uint64 * 6),
                ('process_memory', C.c_size_t), ('job_memory', C.c_size_t),
                ('peak_process_memory', C.c_size_t), ('peak_job_memory', C.c_size_t)]


class Accounting(C.Structure):
    _fields_ = [('times', C.c_int64 * 4), ('faults', C.c_uint32),
                ('total', C.c_uint32), ('active', C.c_uint32), ('terminated', C.c_uint32)]


class Job:
    def __init__(self, process_handle):
        self.k = k = C.WinDLL('kernel32', use_last_error=True)
        k.CreateJobObjectW.argtypes = [C.c_void_p, W.LPCWSTR]
        k.CreateJobObjectW.restype = W.HANDLE
        k.SetInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, C.c_uint32]
        k.SetInformationJobObject.restype = W.BOOL
        k.QueryInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, C.c_uint32, C.c_void_p]
        k.QueryInformationJobObject.restype = W.BOOL
        k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
        k.AssignProcessToJobObject.restype = W.BOOL
        k.TerminateJobObject.argtypes = [W.HANDLE, W.UINT]
        k.TerminateJobObject.restype = W.BOOL
        k.CloseHandle.argtypes = [W.HANDLE]
        k.CloseHandle.restype = W.BOOL
        self.handle = k.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError('Cannot own caption subprocesses.')
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if (not k.SetInformationJobObject(self.handle, 9, C.byref(limits), C.sizeof(limits)) or
                not k.AssignProcessToJobObject(self.handle, process_handle)):
            k.CloseHandle(self.handle)
            self.handle = None
            raise OSError('Cannot isolate caption subprocess lifetime; capture not started.')

    def stop(self):
        if not self.handle:
            return
        if not self.k.TerminateJobObject(self.handle, 1):
            raise OSError('Could not terminate caption subprocess job.')
        deadline = time.monotonic() + 3
        while True:
            info = Accounting()
            if not self.k.QueryInformationJobObject(self.handle, 1, C.byref(info), C.sizeof(info), None):
                raise OSError('Cannot confirm caption subprocess stop.')
            if info.active == 0:
                self.k.CloseHandle(self.handle)
                self.handle = None
                return
            if time.monotonic() >= deadline:
                raise OSError('Caption subprocess shutdown not confirmed.')
            time.sleep(0.01)
