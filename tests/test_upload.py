import io
import os
import time

import numpy as np
import pandas as pd
import pytest
from flask import Flask

from chartbot import profiler, session, upload
from chartbot.config import config


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_ROOT", str(tmp_path / "sessions"))
    return str(tmp_path / "sessions")


def write(tmp_path, name, data: bytes) -> str:
    path = tmp_path / name
    path.write_bytes(data)
    return str(path)


def read(tmp_path, data: bytes):
    df, notes = upload.read_csv(write(tmp_path, "x.csv", data))
    return df, notes


def test_utf8_bom(tmp_path):
    df, _ = read(tmp_path, "﻿name,score\nAda,1\nBo,2\n".encode("utf-8"))
    assert list(df.columns) == ["name", "score"]


def test_semicolon(tmp_path):
    df, _ = read(tmp_path, b"a;b;c\n1;2;3\n4;5;6\n")
    assert list(df.columns) == ["a", "b", "c"] and len(df) == 2


def test_tab(tmp_path):
    df, _ = read(tmp_path, b"a\tb\n1\t2\n3\t4\n")
    assert list(df.columns) == ["a", "b"]


def test_latin1(tmp_path):
    df, _ = read(tmp_path, "city,n\nMünchen,1\nZürich,2\n".encode("cp1252"))
    assert "München" in set(df["city"])


def test_header_only_rejected(tmp_path):
    with pytest.raises(upload.IngestError):
        read(tmp_path, b"a,b,c\n")


def test_empty_rejected(tmp_path):
    with pytest.raises(upload.IngestError):
        read(tmp_path, b"   \n")


def test_single_column(tmp_path):
    df, _ = read(tmp_path, b"value\n1\n2\n3\n")
    assert list(df.columns) == ["value"] and len(df) == 3


def test_duplicate_headers(tmp_path):
    df, _ = read(tmp_path, b"a,a,a,\n1,2,3,4\n")
    assert list(df.columns) == ["a", "a_2", "a_3", "column_4"]


def test_money_and_percent(tmp_path):
    df, notes = read(tmp_path, b'price,rate\n"$1,200.50",12.5%\n"$300",8%\n"($50)",1%\n')
    assert df["price"].tolist() == [1200.5, 300.0, -50.0]
    assert df["rate"].tolist() == [12.5, 8.0, 1.0]
    assert len(notes) == 2


def test_mixed_date_formats(tmp_path):
    df, _ = read(tmp_path, b"when,v\n2024-01-05,1\n2024/02/10,2\nMarch 3 2024,3\n")
    assert pd.api.types.is_datetime64_any_dtype(df["when"])


def test_plain_numbers_not_dates(tmp_path):
    df, _ = read(tmp_path, b"year,v\n2020,1\n2021,2\n")
    assert pd.api.types.is_numeric_dtype(df["year"])


def test_profile_shape_and_geo(tmp_path):
    csv = b"state,lat,lon,sales,day\nCA,1,2,10,2024-01-01\nNew York,3,4,20,2024-01-02\nTX,5,6,30,2024-01-03\n"
    df, _ = read(tmp_path, csv)
    p = profiler.profile_dataframe(df)
    by_name = {c["name"]: c for c in p["columns"]}
    assert p["rows"] == 3
    assert by_name["state"]["geo"] == "us_state"
    assert by_name["lat"]["geo"] == "latitude" and by_name["lon"]["geo"] == "longitude"
    assert by_name["sales"]["min"] == 10 and by_name["sales"]["max"] == 30
    assert by_name["day"]["is_date"] is True
    assert len(p["first_rows"]) == 3
    assert "top_values" in by_name["state"]


def test_wide_file_summarised(tmp_path):
    wide = pd.DataFrame(np.arange(5 * 100).reshape(5, 100), columns=[f"c{i}" for i in range(100)])
    p = profiler.profile_dataframe(wide)
    assert len(p["columns"]) == config.PROFILE_MAX_COLUMNS
    assert len(p["omitted_columns"]) == 40
    assert len(profiler.column_names(p)) == 100


def test_ttl_cleanup(root):
    old = session.create_session()
    new = session.create_session()
    past = time.time() - 7200
    os.utime(session.session_dir(old), (past, past))
    assert session.cleanup_expired() == 1
    assert not session.exists(old) and session.exists(new)


def test_session_id_validation(root):
    with pytest.raises(ValueError):
        session.session_dir("../etc")


def make_client():
    app = Flask(__name__)
    app.register_blueprint(upload.bp)
    return app.test_client()


def test_route_success_and_parquet(root):
    client = make_client()
    res = client.post("/upload", data=b"a,b\n1,2\n3,4\n", headers={"X-Filename": "t.csv"})
    assert res.status_code == 200
    body = res.get_json()
    assert body["rows"] == 2
    assert len(session.load_dataframe(body["session_id"])) == 2


def test_route_rejects_non_csv(root):
    res = make_client().post("/upload", data=b"x", headers={"X-Filename": "t.xlsx"})
    assert res.status_code == 400


def test_route_enforces_cap(root, monkeypatch):
    object.__setattr__(config, "MAX_UPLOAD_MB", 1)
    try:
        res = make_client().post("/upload", data=b"a\n" + b"1\n" * (1024 * 1024), headers={"X-Filename": "t.csv"})
        assert res.status_code == 413
    finally:
        object.__setattr__(config, "MAX_UPLOAD_MB", 100)


@pytest.mark.slow
def test_100mb_file(root):
    """A real 100 MB upload through the streaming route. Run with: pytest -m slow"""
    rng = np.random.default_rng(0)
    rows = 2_300_000
    df = pd.DataFrame({
        "id": np.arange(rows),
        "region": rng.choice(["North", "South", "East", "West"], rows),
        "sales": rng.random(rows) * 1000,
        "units": rng.integers(0, 500, rows),
        "note": rng.choice(["alpha", "bravo", "charlie"], rows),
    })
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    data = buf.getvalue()
    header, body = data.split(b"\n", 1)
    data = header + b"\n" + body * max(1, (95 * 1024 * 1024) // len(body))
    assert len(data) <= 100 * 1024 * 1024
    start = time.time()
    res = make_client().post("/upload", data=data, headers={"X-Filename": "big.csv"})
    assert res.status_code == 200, res.get_json()
    print(f"100 MB ingest took {time.time() - start:.1f}s")
