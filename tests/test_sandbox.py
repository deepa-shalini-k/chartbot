import time

import pandas as pd
import pytest

from chartbot import sandbox
from chartbot.errors import TransformError

GOOD = """
def transform(df):
    out = df.groupby("region", as_index=False)["sales"].sum()
    out["share"] = out["sales"] / out["sales"].sum()
    return out
"""


@pytest.fixture
def df():
    return pd.DataFrame({"region": ["N", "S", "N", "S"], "sales": [1.0, 2.0, 3.0, 4.0]})


def test_good_transform_runs(df):
    out = sandbox.run_transform(GOOD, df)
    assert list(out.columns) == ["region", "sales", "share"]
    assert out.loc[out.region == "N", "sales"].iloc[0] == 4.0


@pytest.mark.parametrize("code", [
    "import os\ndef transform(df):\n    return df",
    "from os import system\ndef transform(df):\n    return df",
    "import subprocess\ndef transform(df):\n    return df",
    "import socket\ndef transform(df):\n    return df",
    "def transform(df):\n    import os\n    return df",
    "def transform(df):\n    return __import__('os').listdir('.')",
    "def transform(df):\n    open('x.txt', 'w').write('hi')\n    return df",
    "def transform(df):\n    return pd.read_csv('/etc/passwd')",
    "def transform(df):\n    df.to_csv('leak.csv')\n    return df",
    "def transform(df):\n    df.to_pickle('x.pkl')\n    return df",
    "def transform(df):\n    np.save('x.npy', df.values)\n    return df",
    "def transform(df):\n    return df.__class__.__mro__",
    "def transform(df):\n    return eval('1+1')",
    "def transform(df):\n    exec('x=1')\n    return df",
    "def transform(df):\n    return df.query('@__import__(\"os\")')",
    "def transform(df):\n    return '{0.__class__}'.format(df)",
    "def transform(df):\n    return getattr(df, 'to_csv')",
    "def transform(df):\n    with open('f') as f:\n        pass\n    return df",
    "class X:\n    pass\ndef transform(df):\n    return df",
    "def transform(df, extra):\n    return df",
    "x = 1",
    "def transform(df)\n    return df",
])
def test_unsafe_or_invalid_code_rejected(code, df):
    with pytest.raises(TransformError):
        sandbox.run_transform(code, df)


def test_infinite_loop_is_killed(df):
    start = time.time()
    with pytest.raises(TransformError) as info:
        sandbox.run_transform("def transform(df):\n    while True:\n        pass", df, timeout=3)
    assert "longer than" in str(info.value)
    assert time.time() - start < 15


def test_memory_bomb_is_stopped(df):
    code = "def transform(df):\n    hog = []\n    while True:\n        hog.append(np.ones(10_000_000))"
    with pytest.raises(TransformError):
        sandbox.run_transform(code, df, memory_mb=400, timeout=30)


def test_non_dataframe_result_rejected(df):
    with pytest.raises(TransformError) as info:
        sandbox.run_transform("def transform(df):\n    return 5", df)
    assert "DataFrame" in str(info.value)


def test_row_cap_enforced(df):
    code = "def transform(df):\n    return pd.DataFrame({'a': range(1000)})"
    with pytest.raises(TransformError) as info:
        sandbox.run_transform(code, df, max_rows=100)
    assert "limit" in str(info.value)


def test_runtime_error_reported_for_retry(df):
    with pytest.raises(TransformError) as info:
        sandbox.run_transform("def transform(df):\n    return df['missing']", df)
    assert "KeyError" in str(info.value)


def test_api_keys_not_visible_to_child(df, monkeypatch):
    monkeypatch.setenv("API_KEY", "sk-secret")
    code = "def transform(df):\n    return pd.DataFrame({'leaked': [str(len(df))]})"
    assert sandbox.run_transform(code, df).iloc[0, 0] == "4"
    assert "API_KEY" not in sandbox._clean_env()


def test_pd_api_types_still_allowed(df):
    code = "def transform(df):\n    return df[[c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]]"
    assert list(sandbox.run_transform(code, df).columns) == ["sales"]
