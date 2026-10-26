"""CSV ingestion (encoding and delimiter sniffing, tidy-up, Parquet) and the streaming upload route."""
import csv
import os
import re
from urllib.parse import unquote

import pandas as pd
from flask import Blueprint, jsonify, request

from chartbot import profiler, session, tracing
from chartbot.config import config

SAMPLE_BYTES = 64 * 1024
DELIMITERS = [",", ";", "\t", "|"]

_MONEY_RE = re.compile(r"^\s*[-(]?\s*[$£€¥]?\s*-?[\d,]+(\.\d+)?\s*[)]?\s*$")
_PERCENT_RE = re.compile(r"^\s*-?[\d,]*\.?\d+\s*%\s*$")
_DATE_LIKE = (
    r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}"
    r"|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}"
    r"|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4}"
    r"|^\d{4}-\d{2}$"
)


class IngestError(Exception):
    """A user-facing problem with the uploaded file."""


def detect_encoding(sample: bytes) -> str:
    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError as error:
        # A multi-byte character cut off at the end of the sample is not evidence of another encoding
        if error.start >= len(sample) - 4:
            return "utf-8"
    return "cp1252"


def detect_delimiter(text: str) -> str:
    lines = [line for line in text.splitlines()[:20] if line.strip()]
    if not lines:
        return ","
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines), delimiters="".join(DELIMITERS))
        if dialect.delimiter in DELIMITERS:
            return dialect.delimiter
    except csv.Error:
        pass
    counts = {d: sum(line.count(d) for line in lines) for d in DELIMITERS}
    best = max(counts, key=counts.get)
    return best if counts[best] else ","


def _clean_headers(columns) -> list[str]:
    """Strip names, name blank headers, and make duplicates unique (a, a_2, a_3)."""
    used: set[str] = set()
    cleaned = []
    for index, name in enumerate(columns):
        name = str(name).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{index + 1}"
        candidate, n = name, 1
        while candidate in used:
            n += 1
            candidate = f"{name}_{n}"
        used.add(candidate)
        cleaned.append(candidate)
    return cleaned


def _parse_number(value):
    if pd.isna(value):
        return None
    text = str(value).strip()
    negative = (text.startswith("(") and text.endswith(")")) or text.startswith("-")
    digits = re.sub(r"[^\d.]", "", text)
    if not digits or digits == ".":
        return None
    number = float(digits)
    return -number if negative else number


def _numeric_from_text(series: pd.Series) -> tuple[pd.Series, str] | None:
    """Parse money ("$1,200", "(300)") or percent ("12.5%") text. None when the column is not that."""
    values = series.dropna().astype(str)
    if values.empty:
        return None
    sample = values.head(500)
    percent_share = sample.map(lambda v: bool(_PERCENT_RE.match(v))).mean()
    money_share = sample.map(lambda v: bool(_MONEY_RE.match(v)) and bool(re.search(r"[$£€¥(]|,", v))).mean()
    if percent_share >= 0.9:
        kind = "percent"
    elif money_share >= 0.9:
        kind = "money"
    else:
        return None
    result = series.map(_parse_number).astype("float64")
    if result.notna().sum() < 0.9 * series.notna().sum():
        return None
    return result, kind


def _maybe_datetime(series: pd.Series) -> pd.Series | None:
    values = series.dropna()
    if values.empty:
        return None
    sample = values.astype(str).head(500)
    if sample.str.contains(_DATE_LIKE, regex=True).mean() < 0.9:
        return None
    parsed = pd.to_datetime(series, errors="coerce", format="mixed")
    if parsed.notna().sum() >= 0.9 * series.notna().sum():
        return parsed
    return None


def tidy(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Fix headers and convert text columns that are really numbers or dates."""
    notes: list[str] = []
    df = df.copy()
    df.columns = _clean_headers(df.columns)
    for column in df.columns:
        if df[column].dtype != object:
            continue
        stripped = df[column].astype("string").str.strip()
        df[column] = stripped.astype(object).where(stripped.notna() & (stripped != ""), None)
        numeric = _numeric_from_text(df[column])
        if numeric is not None:
            df[column] = numeric[0]
            notes.append(f"{column}: read as numbers from {numeric[1]} text")
            continue
        parsed = _maybe_datetime(df[column])
        if parsed is not None:
            df[column] = parsed
            notes.append(f"{column}: read as dates")
    return df, notes


def read_csv(file_path: str) -> tuple[pd.DataFrame, list[str]]:
    with open(file_path, "rb") as handle:
        sample = handle.read(SAMPLE_BYTES)
    if not sample.strip():
        raise IngestError("The file is empty.")
    encoding = detect_encoding(sample)
    delimiter = detect_delimiter(sample.decode(encoding, errors="replace"))
    try:
        # pandas renames duplicate headers itself ("a.1"); read the raw header so tidy() names them consistently
        with open(file_path, encoding=encoding, newline="") as handle:
            raw_header = next(csv.reader(handle, delimiter=delimiter), [])
        df = pd.read_csv(file_path, sep=delimiter, encoding=encoding, low_memory=False, skip_blank_lines=True)
        if len(raw_header) == len(df.columns):
            df.columns = raw_header
    except pd.errors.EmptyDataError:
        raise IngestError("The file is empty.")
    except pd.errors.ParserError as error:
        raise IngestError(f"The file could not be read as a CSV: {error}")
    if len(df.columns) == 0:
        raise IngestError("No columns were found in the file.")
    if len(df) == 0:
        raise IngestError("The file has a header row but no data rows.")
    return tidy(df)


def _parquet_safe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for column in df.columns:
        if df[column].dtype == object:
            df[column] = df[column].map(lambda v: v if v is None or isinstance(v, str) else str(v))
    return df


def ingest(file_path: str, session_id: str, root: str | None = None) -> dict:
    """Convert the raw upload to Parquet, profile it, and save both in the session. Returns the profile."""
    df, notes = read_csv(file_path)
    df = _parquet_safe(df)
    df.to_parquet(session.path(session_id, "data.parquet", root), index=False)
    profile = profiler.profile_dataframe(df)
    profile["notes"] = notes
    session.save_json(session_id, "profile.json", profile, root)
    try:
        os.remove(file_path)
    except OSError:
        pass
    return profile


bp = Blueprint("upload", __name__)


@bp.post("/upload")
def upload_route():
    """A new upload starts a new traced request: the id goes back to the browser (session-store) and into meta.json."""
    request_id = tracing.new_request_id()
    with tracing.bind(request_id), tracing.traced("upload") as span:
        response, status = _receive(request_id, span)
        if status >= 400:
            span.outcome, span.error = "error", response.get_json().get("error")
        return response, status


def _receive(request_id: str, span):
    """Stream the request body to disk (raw body, filename in a header), enforcing the size cap."""
    session.cleanup_expired()
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    filename = os.path.basename(unquote(request.headers.get("X-Filename", "upload.csv")))
    span.set(filename=filename, declared_bytes=request.content_length)
    if not filename.lower().endswith(".csv"):
        return jsonify(error="Only CSV files are supported."), 400
    declared = request.content_length
    if declared is not None and declared > limit:
        return jsonify(error=f"The file is larger than {config.MAX_UPLOAD_MB} MB."), 413

    session_id = session.create_session()
    span.set(session_id=session_id)
    raw_path = session.path(session_id, "upload.csv")
    written = 0
    try:
        with open(raw_path, "wb") as out:
            while True:
                chunk = request.stream.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > limit:
                    raise IngestError(f"The file is larger than {config.MAX_UPLOAD_MB} MB.")
                out.write(chunk)
        span.set(bytes_received=written)
        profile = ingest(raw_path, session_id)
    except IngestError as error:
        session.delete_session(session_id)
        return jsonify(error=str(error)), 413 if "larger than" in str(error) else 400
    except Exception as error:
        span.set(exception=f"{type(error).__name__}: {error}")
        session.delete_session(session_id)
        return jsonify(error="The file could not be read. Check that it is a valid CSV."), 400

    session.save_json(session_id, "meta.json", {"filename": filename, "request_id": request_id})
    columns = len(profile["columns"]) + len(profile.get("omitted_columns", []))
    span.set(rows=profile["rows"], columns=columns)
    return jsonify(session_id=session_id, filename=filename, rows=profile["rows"], columns=columns, request_id=request_id), 200
