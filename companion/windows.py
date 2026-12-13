"""Native Windows APIs for owned subprocesses, desktop identity and live beacons."""

import ctypes as ct
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache

DWORD = ct.c_uint32
HANDLE = ct.c_void_p
CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001
SYNCHRONIZE = 0x00100000
WAIT_TIMEOUT = 258
TH32CS_SNAPTHREAD = 0x00000004
THREAD_SUSPEND_RESUME = 0x0002
APP_ID = "com.minecompanion.desktop"


class _Limits(ct.Structure):
    _fields_ = [
        ("process_time", ct.c_int64),
        ("job_time", ct.c_int64),
        ("flags", DWORD),
        ("minimum", ct.c_size_t),
        ("maximum", ct.c_size_t),
        ("active", DWORD),
        ("affinity", ct.c_size_t),
        ("priority", DWORD),
        ("scheduling", DWORD),
    ]


class _ExtendedLimits(ct.Structure):
    _fields_ = [
        ("basic", _Limits),
        ("io_counters", ct.c_uint64 * 6),
        ("memory_limits", ct.c_size_t * 4),
    ]


class _Thread(ct.Structure):
    _fields_ = [
        ("size", DWORD),
        ("usage", DWORD),
        ("tid", DWORD),
        ("pid", DWORD),
        ("priority", ct.c_int32),
        ("delta", ct.c_int32),
        ("flags", DWORD),
    ]


@cache
def _kernel():
    api = ct.WinDLL("kernel32.dll", use_last_error=True)
    for name, result, *arguments in (
        ("CloseHandle", ct.c_int, HANDLE),
        ("CreateJobObjectW", HANDLE, HANDLE, ct.c_wchar_p),
        ("SetInformationJobObject", ct.c_int, HANDLE, ct.c_int, HANDLE, DWORD),
        ("AssignProcessToJobObject", ct.c_int, HANDLE, HANDLE),
        ("OpenProcess", HANDLE, DWORD, ct.c_int, DWORD),
        ("WaitForSingleObject", DWORD, HANDLE, DWORD),
        ("CreateToolhelp32Snapshot", HANDLE, DWORD, DWORD),
        ("Thread32First", ct.c_int, HANDLE, ct.POINTER(_Thread)),
        ("Thread32Next", ct.c_int, HANDLE, ct.POINTER(_Thread)),
        ("OpenThread", HANDLE, DWORD, ct.c_int, DWORD),
        ("ResumeThread", DWORD, HANDLE),
    ):
        function = getattr(api, name)
        function.restype = result
        function.argtypes = arguments
    return api


def set_app_identity() -> None:
    # Must run before QApplication creates any top-level windows.
    configure = ct.WinDLL("shell32.dll").SetCurrentProcessExplicitAppUserModelID
    configure.argtypes = [ct.c_wchar_p]
    configure.restype = ct.c_int32
    if configure(APP_ID) < 0:
        raise OSError("Unable to set the desktop application ID")


@contextmanager
def _handle(handle: int) -> Iterator[int]:
    if not handle or handle == HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        yield handle
    finally:
        _kernel().CloseHandle(handle)


def pid_alive(pid: int) -> bool:
    """os.kill(pid, 0) would terminate the target on Windows."""
    if not 0 < pid <= 0xFFFFFFFF:
        return False
    api = _kernel()
    try:
        with _handle(api.OpenProcess(SYNCHRONIZE, False, pid)) as process:
            return api.WaitForSingleObject(process, 0) == WAIT_TIMEOUT
    except OSError:
        return False


def _resume_primary(pid: int) -> None:
    # Python's Popen closes the primary thread handle after CreateProcess.
    # A suspended child has exactly one thread before its entry point runs.
    api = _kernel()
    with _handle(api.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)) as snapshot:
        entry = _Thread(size=ct.sizeof(_Thread))
        valid = api.Thread32First(snapshot, ct.byref(entry))
        while valid:
            if entry.pid == pid:
                with _handle(api.OpenThread(THREAD_SUSPEND_RESUME, False, entry.tid)) as thread:
                    if api.ResumeThread(thread) == 0xFFFFFFFF:
                        raise ct.WinError(ct.get_last_error())
                return
            entry.size = ct.sizeof(_Thread)
            valid = api.Thread32Next(snapshot, ct.byref(entry))
    raise ProcessLookupError("Suspended child exited before assignment")


@contextmanager
def owned_job(pid: int) -> Iterator[None]:
    """Run a suspended child in its own non-inheritable kill-on-close job."""
    api = _kernel()
    with _handle(api.CreateJobObjectW(None, None)) as job:
        limits = _ExtendedLimits()
        limits.basic.flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not api.SetInformationJobObject(
            job, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ct.byref(limits), ct.sizeof(limits)
        ):
            raise ct.WinError(ct.get_last_error())
        with _handle(api.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)) as child:
            if not api.AssignProcessToJobObject(job, child):
                raise ct.WinError(ct.get_last_error())
            _resume_primary(pid)
        yield
