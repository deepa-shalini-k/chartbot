"""Central look: colour-vision-friendly palettes, white background, height, titles."""
import plotly.graph_objects as go

from chartbot.config import config

OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#56B4E9", "#CC79A7", "#F0E442", "#000000"]
SAFE = [
    "#88CCEE", "#CC6677", "#DDCC77", "#117733", "#332288", "#AA4499",
    "#44AA99", "#999933", "#882255", "#661100", "#6699CC",
]
SEQUENTIAL = "Viridis"
SEQUENTIAL_ALT = "Cividis"
DIVERGING = "RdBu"

NAMED_COLOURS = {
    "red": "#D55E00", "orange": "#E69F00", "yellow": "#F0E442", "green": "#009E73", "blue": "#0072B2",
    "purple": "#CC79A7", "pink": "#CC79A7", "sky blue": "#56B4E9", "black": "#000000", "grey": "#777777",
    "gray": "#777777",
}


def categorical_palette(n: int) -> list[str]:
    """Okabe-Ito for up to 8 categories, Safe for up to 11, then Safe repeated (callers add symbols/Other)."""
    if n <= len(OKABE_ITO):
        return OKABE_ITO
    return SAFE


def user_colours(colors: list[str] | None) -> list[str] | None:
    """User-named colours override the palettes. Accepts hex codes, CSS names and a few friendly names."""
    if not colors:
        return None
    return [NAMED_COLOURS.get(c.strip().lower(), c.strip()) for c in colors]


def apply_layout(fig: go.Figure, title: str, labels: dict | None = None, has_legend_var: bool = False) -> go.Figure:
    fig.update_layout(
        title=title,
        height=config.CHART_HEIGHT,
        plot_bgcolor="white",
        paper_bgcolor="white",
        font={"family": "Inter, Arial, sans-serif"},
    )
    fig.update_geos(bgcolor="white")
    fig.update_xaxes(gridcolor="#EAECF0")
    fig.update_yaxes(gridcolor="#EAECF0")
    if not has_legend_var:
        fig.update_layout(showlegend=False if len(fig.data) <= 1 else fig.layout.showlegend)
    return fig
