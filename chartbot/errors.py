"""Errors the pipeline turns into outcomes."""


class ChartbotError(Exception):
    """Base class. `code` is a machine-readable reason, `message` is safe to show the user."""

    code = "error"

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class SpecInvalid(ChartbotError):
    """The spec does not fit the dataframe (missing column, wrong type, missing required argument)."""

    code = "invalid_spec"

    def __init__(self, errors: list[str], repairable: bool = True):
        super().__init__("; ".join(errors))
        self.errors = errors
        self.repairable = repairable  # False when asking the model again cannot help (the data is the problem, not the spec)


class EmptyResult(ChartbotError):
    """A filter or transform left nothing to plot."""

    code = "empty_result"


class RecipeError(ChartbotError):
    """The recipe could not build the chart from this data."""

    code = "render_failed"


class TransformError(ChartbotError):
    """The transform failed in the sandbox or returned something unusable."""

    code = "transform_failed"
