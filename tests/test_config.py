from chartbot.config import Config


def test_defaults():
    c = Config()
    assert c.MAX_UPLOAD_MB == 100
    assert c.SESSION_TTL_SECONDS == 3600
    assert c.MODEL_MAIN == "claude-sonnet-5-5"
    assert c.MODEL_RETRY == "claude-opus-5-5"
    assert c.PIE_MAX_SLICES == 8
    assert c.BAR_MAX_CATEGORIES == 50
    assert c.MAX_POINTS == 50_000
    assert c.MAX_SUGGESTIONS == 3


def test_env_override(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "5")
    assert Config().MAX_UPLOAD_MB == 5


def test_bad_env_falls_back(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "abc")
    assert Config().MAX_UPLOAD_MB == 100
