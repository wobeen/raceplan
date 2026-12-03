"""Windows Job Objects: one per comparison, so its whole process tree can be stopped and nothing outlives it.

A process put in a job before it starts any child keeps every descendant in that job (breakaway is not allowed).
The worker is therefore created suspended, assigned, and only then resumed: a venv's python.exe is a launcher that
starts the real interpreter at once, and a child it starts before the assignment would be outside the job.
Terminating the job stops all of them, even ones whose parent has already exited, and with KILL_ON_JOB_CLOSE closing
the last handle does the same: when the explorer ends, however it ends, the operating system stops what it started.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import threading

_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_TH32CS_SNAPTHREAD = 0x00000004
_THREAD_SUSPEND_RESUME = 0x0002
_INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value


class _ThreadEntry(ctypes.Structure):
    _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ThreadID', wintypes.DWORD),
                ('th32OwnerProcessID', wintypes.DWORD), ('tpBasePri', wintypes.LONG), ('tpDeltaPri', wintypes.LONG),
                ('dwFlags', wintypes.DWORD)]


class _IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                                                        'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]


class _BasicLimits(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64),
                ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD), ('SchedulingClass', wintypes.DWORD)]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [('BasicLimitInformation', _BasicLimits), ('IoInfo', _IoCounters),
                ('ProcessMemoryLimit', ctypes.c_size_t), ('JobMemoryLimit', ctypes.c_size_t),
                ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]


def _kernel32():
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.SetInformationJobObject.restype = wintypes.BOOL
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateJobObject.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Thread32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry)]
    kernel32.Thread32First.restype = wintypes.BOOL
    kernel32.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry)]
    kernel32.Thread32Next.restype = wintypes.BOOL
    kernel32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenThread.restype = wintypes.HANDLE
    kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    kernel32.ResumeThread.restype = wintypes.DWORD
    return kernel32


def resume_suspended(pid):
    """Resume a process created with CREATE_SUSPENDED. Every thread of the new process is resumed once (a thread that
    something else injected is running already, so that is a no-op for it); at least one must have been suspended.
    Raises OSError if that cannot be done."""
    kernel32 = _kernel32()
    snapshot = kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPTHREAD, 0)
    if not snapshot or snapshot == _INVALID_HANDLE_VALUE:
        _fail('CreateToolhelp32Snapshot')
    try:
        entry = _ThreadEntry(dwSize=ctypes.sizeof(_ThreadEntry))
        threads = []
        more = kernel32.Thread32First(snapshot, ctypes.byref(entry))
        while more:
            if entry.th32OwnerProcessID == pid:
                threads.append(entry.th32ThreadID)
            more = kernel32.Thread32Next(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    resumed = False
    for thread_id in threads:
        thread = kernel32.OpenThread(_THREAD_SUSPEND_RESUME, False, thread_id)
        if not thread:
            _fail('OpenThread')
        try:
            previous = kernel32.ResumeThread(thread)
            if previous == 0xFFFFFFFF:
                _fail('ResumeThread')
            resumed = resumed or previous > 0
        finally:
            kernel32.CloseHandle(thread)
    if not resumed:
        raise OSError(f'process {pid} had no suspended thread to resume ({len(threads)} threads)')


def _fail(what, code=None):
    raise ctypes.WinError(ctypes.get_last_error() if code is None else code, f'{what} failed')


class KillOnCloseJob:
    """A job that kills its processes when terminated or when its handle closes. terminate() and close() may be
    called from different threads and more than once; the handle is never used after it is closed."""

    def __init__(self):
        self._kernel32 = _kernel32()
        self._lock = threading.Lock()
        self._handle = self._kernel32.CreateJobObjectW(None, None)
        if not self._handle:
            _fail('CreateJobObject')
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self._kernel32.SetInformationJobObject(self._handle, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                                      ctypes.byref(limits), ctypes.sizeof(limits)):
            code = ctypes.get_last_error()  # Kept before close() can overwrite it.
            self.close()
            _fail('SetInformationJobObject', code)

    def assign(self, process):
        """Put a subprocess.Popen in the job; do this before it is allowed to start children."""
        with self._lock:
            if not self._handle or not self._kernel32.AssignProcessToJobObject(self._handle, int(process._handle)):
                _fail('AssignProcessToJobObject')

    def terminate(self):
        """Kill every process in the job; False if that could not be done (already closed, or Windows refused)."""
        with self._lock:
            return bool(self._handle) and bool(self._kernel32.TerminateJobObject(self._handle, 1))

    def close(self):
        """Release the job; any process still in it is killed (KILL_ON_JOB_CLOSE)."""
        with self._lock:
            handle, self._handle = self._handle, None
            if handle:
                self._kernel32.CloseHandle(handle)
