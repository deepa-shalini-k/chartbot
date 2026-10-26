"""Central configuration. Every tunable lives here, overridable by environment variable."""
import os
import tempfile
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Config:
    # Upload and sessions
    MAX_UPLOAD_MB: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 100))
    SESSION_TTL_SECONDS: int = field(default_factory=lambda: _int("SESSION_TTL_SECONDS", 3600))
    SESSION_ROOT: str = field(
        default_factory=lambda: os.getenv("SESSION_ROOT", os.path.join(tempfile.gettempdir(), "chartbot_sessions"))
    )

    # Profiling
    PROFILE_TOP_VALUES: int = 8
    PROFILE_LOW_CARDINALITY: int = 30
    PROFILE_MAX_COLUMNS: int = 60  # wide files are summarised beyond this

    # Models
    MODEL_MAIN: str = field(default_factory=lambda: os.getenv("MODEL_MAIN", "claude-sonnet-5-5"))
    MODEL_RETRY: str = field(default_factory=lambda: os.getenv("MODEL_RETRY", "claude-opus-5-5"))
    USE_FALLBACKS: bool = field(default_factory=lambda: os.getenv("USE_FALLBACKS", "1") == "1")
    MAX_OUTPUT_TOKENS: int = 4000
    TRANSFORM_MAX_TOKENS: int = 3000

    # Hard caps (tune after testing)
    PIE_MAX_SLICES: int = field(default_factory=lambda: _int("PIE_MAX_SLICES", 8))
    BAR_MAX_CATEGORIES: int = field(default_factory=lambda: _int("BAR_MAX_CATEGORIES", 50))
    MAX_POINTS: int = field(default_factory=lambda: _int("MAX_POINTS", 50_000))
    MAX_RECIPE_ROWS: int = field(default_factory=lambda: _int("MAX_RECIPE_ROWS", 200_000))
    MAX_SUGGESTIONS: int = 3

    # Sandbox
    SANDBOX_TIMEOUT_S: float = field(default_factory=lambda: _float("SANDBOX_TIMEOUT_S", 30.0))
    SANDBOX_MEMORY_MB: int = field(default_factory=lambda: _int("SANDBOX_MEMORY_MB", 2048))
    TRANSFORM_MAX_ROWS: int = field(default_factory=lambda: _int("TRANSFORM_MAX_ROWS", 200_000))

    # Rendering
    CHART_HEIGHT: int = 800


config = Config()
