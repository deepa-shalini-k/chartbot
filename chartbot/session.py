"""Per-session directories on shared disk, so any gunicorn worker can serve any request."""
import json
import os
import re
import shutil
import time
import uuid

import pandas as pd

from chartbot.config import config

_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def _root(root: str | None) -> str:
    path = root or config.SESSION_ROOT
    os.makedirs(path, exist_ok=True)
    return path


def is_valid_id(session_id) -> bool:
    return isinstance(session_id, str) and bool(_ID_RE.match(session_id))


def create_session(root: str | None = None) -> str:
    session_id = uuid.uuid4().hex
    os.makedirs(os.path.join(_root(root), session_id))
    return session_id


def session_dir(session_id: str, root: str | None = None) -> str:
    if not is_valid_id(session_id):
        raise ValueError("Invalid session id")
    return os.path.join(_root(root), session_id)


def exists(session_id: str, root: str | None = None) -> bool:
    return is_valid_id(session_id) and os.path.isdir(session_dir(session_id, root))


def path(session_id: str, name: str, root: str | None = None) -> str:
    return os.path.join(session_dir(session_id, root), name)


def touch(session_id: str, root: str | None = None) -> None:
    os.utime(session_dir(session_id, root), None)


def _retry(action, attempts: int = 20):
    """Windows refuses to replace or open a file another process holds for an instant. Retry briefly."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.01 * (attempt + 1))


def save_json(session_id: str, name: str, payload, root: str | None = None) -> None:
    target = path(session_id, name, root)
    tmp = f"{target}.{uuid.uuid4().hex[:8]}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, default=str)
    try:
        _retry(lambda: os.replace(tmp, target))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def load_json(session_id: str, name: str, root: str | None = None):
    def read():
        with open(path(session_id, name, root), encoding="utf-8") as handle:
            return json.load(handle)
    return _retry(read)


def save_text(session_id: str, name: str, text: str, root: str | None = None) -> None:
    with open(path(session_id, name, root), "w", encoding="utf-8") as handle:
        handle.write(text)


def load_text(session_id: str, name: str, root: str | None = None) -> str | None:
    try:
        with open(path(session_id, name, root), encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return None


def load_dataframe(session_id: str, root: str | None = None, name: str = "data.parquet") -> pd.DataFrame:
    return pd.read_parquet(path(session_id, name, root))


def cleanup_expired(root: str | None = None, ttl_seconds: int | None = None, now: float | None = None) -> int:
    """Delete session directories not touched within the TTL. Returns how many were removed."""
    ttl = config.SESSION_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    now = time.time() if now is None else now
    removed = 0
    for entry in os.scandir(_root(root)):
        if entry.is_dir() and is_valid_id(entry.name) and now - entry.stat().st_mtime > ttl:
            shutil.rmtree(entry.path, ignore_errors=True)
            removed += 1
    return removed


def delete_session(session_id: str, root: str | None = None) -> None:
    shutil.rmtree(session_dir(session_id, root), ignore_errors=True)
