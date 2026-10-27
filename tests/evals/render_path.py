"""The offline half of the pipeline, reused by the fixture-health test and by run_eval's render check.

Same calls, same order as pipeline._build_chart for a spec that needs no model-written transform: prep, then dispatch.render,
which validates before it draws. Nothing here talks to the API.
"""
import pandas as pd
import plotly.graph_objects as go

from chartbot import prep
from chartbot.errors import ChartbotError
from chartbot.recipes import dispatch
from chartbot.schema import ChartSpec


def render_spec(spec: ChartSpec, df: pd.DataFrame) -> tuple[go.Figure, list[str]]:
    """Raises a ChartbotError (EmptyResult, SpecInvalid, RecipeError) exactly where the pipeline would."""
    data = prep.run_prep(df, spec.prep)
    return dispatch.render(spec, data)


def try_render(spec: ChartSpec, df: pd.DataFrame) -> tuple[bool, str | None]:
    """(ok, error). Any exception counts as a failure: the eval records it and keeps going."""
    try:
        figure, _ = render_spec(spec, df)
        if not figure.data:
            return False, "the figure has no traces"
        return True, None
    except ChartbotError as error:
        errors = getattr(error, "errors", None)
        return False, f"{type(error).__name__}: {'; '.join(errors[:3]) if errors else getattr(error, 'message', error)}"
    except Exception as error:
        return False, f"{type(error).__name__}: {str(error)[:200]}"
