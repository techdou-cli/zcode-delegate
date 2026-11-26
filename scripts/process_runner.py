"""Contained CLI launch, shipped identically by gemini- and zcode-delegate for standalone installs."""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def has_option(help_text: str, flag: str) -> bool:
    return re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", help_text) is not None


def validate_command(cmd: list[str]) -> None:
    if any("\0" in arg for arg in cmd):
        raise ValueError("CLI arguments must not contain NUL characters")
    if os.name != "nt":
        return
    if cmd[0].lower().endswith((".cmd", ".bat")):
        raise ValueError("Refusing to pass CLI arguments through cmd.exe; use a native or Node entry")
    # CreateProcessW includes the terminating NUL in its 32767 UTF-16 code unit limit.
    units = len(subprocess.list2cmdline(cmd).encode("utf-16-le", errors="surrogatepass")) // 2 + 1
    if units > 32767:
        raise ValueError(
            f"Windows command line is too long ({units} UTF-16 units; limit 32767). "
            "No verified stdin prompt protocol; shorten the task (even --task-file is passed as argv) "
            "and reference workspace files instead of inlining them."
        )


class _WindowsJob:
    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes as w

        class BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD),
            ]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimits), ("IoInfo", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, w.LPCWSTR)
        k32.CreateJobObjectW.restype = w.HANDLE
        k32.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD)
        k32.SetInformationJobObject.restype = w.BOOL
        k32.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
        k32.AssignProcessToJobObject.restype = w.BOOL
        k32.CloseHandle.argtypes = (w.HANDLE,)
        k32.CloseHandle.restype = w.BOOL
        self._assign = k32.AssignProcessToJobObject
        self._close = k32.CloseHandle
        self._win_error = ctypes.WinError
        # Popen exposes the process handle but closes the primary thread handle;
        # use the NT process-level resume operation after the Job assignment.
        self._resume = ctypes.WinDLL("ntdll").NtResumeProcess
        self._resume.argtypes = (w.HANDLE,)
        self._resume.restype = ctypes.c_long

        self.handle = k32.CreateJobObjectW(None, None)  # non-inheritable
        if not self.handle:
            raise self._win_error()
        info = ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            error = self._win_error()
            self.close()
            raise error

    def bind_and_resume(self, proc: subprocess.Popen) -> None:
        handle = int(proc._handle)
        if not self._assign(self.handle, handle):
            raise self._win_error()
        status = self._resume(handle)
        if status < 0:
            raise OSError(f"cannot resume job-contained CLI (NTSTATUS 0x{status & 0xffffffff:08x})")

    def close(self) -> None:
        if self.handle:
            self._close(self.handle)
            self.handle = None


def run_cli(cmd: list[str], *, cwd=None, env=None, timeout=None, capture_output=True) -> subprocess.CompletedProcess:
    validate_command(cmd)
    job = _WindowsJob() if os.name == "nt" else None
    proc = None
    grouped = job is None and capture_output
    try:
        proc = subprocess.Popen(
            cmd, cwd=cwd, env=env,
            encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL if capture_output else None,
            stdout=subprocess.PIPE if capture_output else None,
            stderr=subprocess.PIPE if capture_output else None,
            start_new_session=grouped,
            creationflags=0x00000004 if job else 0,  # CREATE_SUSPENDED
        )
        if job:
            job.bind_and_resume(proc)  # no child code runs before containment
        stdout, stderr = proc.communicate(timeout=timeout)
        return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)
    except BaseException as exc:
        if job:
            job.close()
        if proc is not None:
            if grouped:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
            try:
                proc.kill()  # also handles a suspended launch if assignment failed
            except OSError:
                pass
            try:
                if isinstance(exc, subprocess.TimeoutExpired) and job:
                    exc.stdout, exc.stderr = proc.communicate(timeout=5)
                else:
                    proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        raise
    finally:
        if job:
            job.close()
        if proc is not None:
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()
