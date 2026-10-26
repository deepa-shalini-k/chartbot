"""Child process for model-written transforms. Run only by chartbot.sandbox, never imported by the app.

Usage: python -I sandbox_runner.py CODE_FILE IN_PARQUET OUT_PARQUET MAX_ROWS MEMORY_MB
Prints one JSON line on stdout: {"ok": true, "rows": n} or {"ok": false, "error": "..."}.
"""
import json
import sys

SAFE_BUILTIN_NAMES = [
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "int", "isinstance", "len",
    "list", "map", "max", "min", "pow", "range", "reversed", "round", "set", "slice", "sorted", "str", "sum",
    "tuple", "zip", "True", "False", "None", "Exception", "ValueError", "KeyError", "TypeError", "ZeroDivisionError",
    "IndexError", "AttributeError", "StopIteration", "NotImplementedError",
]


def _limit_memory(megabytes: int) -> None:
    try:
        import resource
    except ImportError:  # Windows: the parent attaches a job object instead
        return
    limit = megabytes * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def _finish(payload: dict, code: int) -> None:
    sys.stdout.write("\n" + json.dumps(payload) + "\n")
    sys.stdout.flush()
    sys.exit(code)


def main() -> None:
    code_file, in_path, out_path, max_rows, memory_mb = sys.argv[1:6]
    _limit_memory(int(memory_mb))
    try:
        import builtins

        import numpy as np
        import pandas as pd

        with open(code_file, encoding="utf-8") as handle:
            source = handle.read()
        safe = {name: getattr(builtins, name) for name in SAFE_BUILTIN_NAMES if hasattr(builtins, name)}
        namespace = {"__builtins__": safe, "pd": pd, "np": np}
        exec(compile(source, "<transform>", "exec"), namespace)
        transform = namespace.get("transform")
        if not callable(transform):
            raise ValueError("The code does not define transform(df).")
        result = transform(pd.read_parquet(in_path))
        if not isinstance(result, pd.DataFrame):
            raise TypeError(f"transform must return a pandas DataFrame, not {type(result).__name__}.")
        if result.empty:
            raise ValueError("transform returned an empty DataFrame.")
        if len(result) > int(max_rows):
            raise ValueError(f"transform returned {len(result):,} rows; the limit is {int(max_rows):,}. Aggregate further.")
        result = result.reset_index(drop=True)
        result.columns = [str(c) for c in result.columns]
        for column in result.columns[result.dtypes == object]:
            result[column] = result[column].map(lambda v: v if v is None or isinstance(v, str) else str(v))
        result.to_parquet(out_path, index=False)
        _finish({"ok": True, "rows": int(len(result)), "columns": list(result.columns)}, 0)
    except MemoryError:
        _finish({"ok": False, "error": "MemoryError: the transform used too much memory."}, 1)
    except SystemExit:
        raise
    except BaseException as error:  # report any failure as data, not a traceback with paths
        _finish({"ok": False, "error": f"{type(error).__name__}: {str(error)[:600]}"}, 1)


if __name__ == "__main__":
    main()
