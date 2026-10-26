"""Run model-written transform(df) code in a locked-down subprocess.

Layers of defence, outermost first:
  1. A scrubbed environment (no API keys) and a throwaway working directory.
  2. Hard timeout (the process is killed) and a memory limit (RLIMIT_AS on POSIX, a job object on Windows).
  3. An AST allowlist run before anything executes: no imports, no dunder or private attributes, no file or
     network entry points of pandas and numpy, no reflection builtins.
  4. In the child, only a short list of builtins exists (no open, no __import__) and only pd and np are provided.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import time

import pandas as pd

from chartbot.config import config
from chartbot.errors import TransformError
from chartbot.tracing import annotate, frame_meta, profile_ref, traced

RUNNER = os.path.join(os.path.dirname(__file__), "sandbox_runner.py")

BLOCKED_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "getattr", "setattr", "delattr",
    "hasattr", "input", "breakpoint", "exit", "quit", "help", "memoryview", "type", "super", "object",
    "os", "sys", "subprocess", "socket", "builtins", "importlib", "pickle", "shutil", "pathlib", "ctypes",
}
BLOCKED_ATTRS = {
    "load", "save", "savez", "savez_compressed", "savetxt", "loadtxt", "genfromtxt", "fromfile", "tofile", "memmap",
    "ctypeslib", "DataSource", "lib", "testing", "f2py", "distutils", "format", "format_map", "eval", "query",
    "style", "io", "core", "compat", "util", "plotting", "system", "popen", "fromregex", "frombuffer",
}
ALLOWED_TO = {
    "to_numeric", "to_datetime", "to_timedelta", "to_numpy", "to_list", "to_dict", "to_frame", "to_period",
    "to_timestamp", "to_series", "to_pydatetime",
}
BLOCKED_NODES = (ast.Import, ast.ImportFrom, ast.ClassDef, ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await,
                 ast.With, ast.AsyncWith, ast.Delete)


def check_code(code: str) -> None:
    """Raise TransformError unless the code is a plain pandas/numpy transform."""
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        raise TransformError(f"SyntaxError: {error.msg} (line {error.lineno})")
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "transform"]
    if len(functions) != 1 or len(functions[0].args.args) != 1:
        raise TransformError("The code must define exactly one function: transform(df).")
    for node in ast.walk(tree):
        if isinstance(node, BLOCKED_NODES):
            raise TransformError(f"Not allowed in a transform: {type(node).__name__} (no imports, classes, with or delete).")
        if isinstance(node, ast.Name) and node.id in BLOCKED_NAMES:
            raise TransformError(f"Not allowed in a transform: the name '{node.id}'.")
        if isinstance(node, ast.Attribute):
            attr = node.attr
            if attr.startswith("_"):
                raise TransformError(f"Not allowed in a transform: the attribute '{attr}'.")
            if attr in BLOCKED_ATTRS or attr.startswith("read_") or (attr.startswith("to_") and attr not in ALLOWED_TO):
                raise TransformError(f"Not allowed in a transform: the attribute '{attr}'.")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "__" in node.value:
            raise TransformError("Not allowed in a transform: a text value containing '__'.")


def _clean_env() -> dict:
    keep = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")
    env = {k: v for k, v in os.environ.items() if k in keep}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2"})
    return env


def _attach_memory_limit(process: subprocess.Popen, megabytes: int):
    """Windows only: put the child in a job object with a per-process memory cap. Returns the handle to keep alive."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class IoCounters(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("Basic", BasicLimits), ("Io", IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    limits = ExtendedLimits()
    limits.Basic.LimitFlags = 0x100 | 0x2000  # PROCESS_MEMORY | KILL_ON_JOB_CLOSE
    limits.ProcessMemoryLimit = megabytes * 1024 * 1024
    kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    kernel.AssignProcessToJobObject(job, int(process._handle))
    return job


@traced("sandbox", inputs=lambda code, df, *a, **k: {"code": code, "input": frame_meta(df), "profile_ref": profile_ref()}, outputs=lambda out: {"output": out})
def run_transform(code: str, df: pd.DataFrame, timeout: float | None = None, memory_mb: int | None = None,
                  max_rows: int | None = None) -> pd.DataFrame:
    """Execute `transform(df)` in the sandbox and return its DataFrame, or raise TransformError."""
    check_code(code)
    timeout = timeout or config.SANDBOX_TIMEOUT_S
    memory_mb = memory_mb or config.SANDBOX_MEMORY_MB
    max_rows = max_rows or config.TRANSFORM_MAX_ROWS
    with tempfile.TemporaryDirectory(prefix="chartbot_sbx_") as work:
        code_file, in_path, out_path = (os.path.join(work, n) for n in ("transform.py", "in.parquet", "out.parquet"))
        began = time.perf_counter()
        with open(code_file, "w", encoding="utf-8") as handle:
            handle.write(code)
        df.to_parquet(in_path, index=False)
        spawned_at, spawn_began = time.time(), time.perf_counter()
        process = subprocess.Popen(
            [sys.executable, "-I", RUNNER, code_file, in_path, out_path, str(max_rows), str(memory_mb)],
            cwd=work, env=_clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        job = _attach_memory_limit(process, memory_mb)
        try:
            stdout, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise TransformError(f"The transform ran longer than {timeout:g} seconds and was stopped.")
        finally:
            if job is not None:
                import ctypes
                ctypes.WinDLL("kernel32").CloseHandle(job)
        waited = time.perf_counter()
        report = None
        for line in reversed((stdout or "").strip().splitlines()):
            try:
                report = json.loads(line)
                break
            except ValueError:
                continue
        _record_timings(report, began, spawn_began, spawned_at, waited)
        if report is None:
            raise TransformError("The transform stopped unexpectedly (it may have used too much memory).")
        if not report.get("ok"):
            raise TransformError(report.get("error", "The transform failed."))
        loaded = time.perf_counter()
        result = pd.read_parquet(out_path)
        annotate(read_result_ms=round((time.perf_counter() - loaded) * 1000, 2))
        return result


def _record_timings(report, began: float, spawn_began: float, spawned_at: float, waited: float) -> None:
    """Where the time went, in ms: write_input (parent), process_start (spawn until the runner's first line), then the
    runner's own imports, load_input, run and serialise, and the parent's read of the result (`read_result_ms`)."""
    child = (report or {}).get("timings") or {}
    entered = child.get("entered_at")
    annotate(timings_ms={
        "write_input": round((spawn_began - began) * 1000, 2),
        "process_start": round((entered - spawned_at) * 1000, 2) if entered else None,
        **{k: v for k, v in child.items() if k != "entered_at"},
        "child_wall": round((waited - spawn_began) * 1000, 2),
    })
