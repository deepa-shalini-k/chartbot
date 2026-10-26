"""Small deterministic fixture dataset shared by the recipe, validator and pipeline tests."""
import numpy as np
import pandas as pd

US = ["California", "Texas", "New York", "Florida", "Illinois", "Ohio", "Georgia", "Washington", "Arizona", "Colorado"]
COUNTRIES = ["France", "Germany", "Japan", "Brazil", "India", "Canada", "Kenya", "Australia"]


def sample_df(rows: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    months = pd.date_range("2022-01-01", periods=24, freq="MS")
    df = pd.DataFrame({
        "region": rng.choice(["North", "South", "East", "West"], rows),
        "state": [US[i % len(US)] for i in range(rows)],
        "country": [COUNTRIES[i % len(COUNTRIES)] for i in range(rows)],
        "category": rng.choice(["Tech", "Furniture", "Office"], rows),
        "segment": rng.choice(["Consumer", "Corporate"], rows),
        "date": [months[i % 24] for i in range(rows)],
        "start_date": [months[i % 24] for i in range(rows)],
        "end_date": [months[i % 24] + pd.Timedelta(days=20 + i % 9) for i in range(rows)],
        "year": [2020 + i % 4 for i in range(rows)],
        "rating": rng.integers(1, 6, rows),
        "sales": rng.random(rows) * 1000 + 50,
        "profit": rng.normal(60, 120, rows),
        "units": rng.integers(1, 50, rows),
        "lat": rng.uniform(25, 48, rows),
        "lon": rng.uniform(-120, -75, rows),
        "theta": rng.uniform(0, 360, rows),
        "a": rng.random(rows) + 0.1,
        "b": rng.random(rows) + 0.1,
        "c": rng.random(rows) + 0.1,
        "source": rng.choice(["Search", "Social", "Email", "Direct"], rows),
        "target": rng.choice(["Landing", "Product", "Cart"], rows),
        "flow": rng.integers(1, 100, rows),
        "before": rng.random(rows) * 50 + 10,
        "after": rng.random(rows) * 50 + 30,
        "label": [f"item_{i % 40}" for i in range(rows)],
    })
    return df


def pivot_df() -> pd.DataFrame:
    df = sample_df()
    return df.pivot_table(index="region", columns="category", values="sales", aggfunc="sum").reset_index()


# One known-good spec per chart type: (args, dataframe builder name)
GOOD_SPECS: dict[str, dict] = {
    "scatter": {"x": "sales", "y": "profit", "color": "region"},
    "line": {"x": "date", "y": "sales", "color": "region"},
    "area": {"x": "date", "y": "sales"},
    "bar": {"x": "region", "y": "sales", "color": "category", "barmode": "group"},
    "funnel": {"x": "units", "y": "category"},
    "strip": {"x": "category", "y": "sales"},
    "box": {"x": "category", "y": "sales", "color": "segment"},
    "violin": {"x": "category", "y": "sales"},
    "histogram": {"x": "sales", "color": "segment"},
    "ecdf": {"x": "sales", "color": "region"},
    "density_heatmap": {"x": "sales", "y": "profit"},
    "density_contour": {"x": "sales", "y": "profit"},
    "timeline": {"x_start": "start_date", "x_end": "end_date", "y": "label", "color": "category"},
    "pie": {"names": "region", "values": "sales"},
    "funnel_area": {"names": "category", "values": "units"},
    "sunburst": {"path": ["region", "category"], "values": "sales"},
    "treemap": {"path": ["region", "category"], "values": "sales", "color": "profit"},
    "icicle": {"path": ["region", "category"], "values": "sales"},
    "imshow": {},
    "scatter_3d": {"x": "sales", "y": "profit", "z": "units", "color": "region"},
    "line_3d": {"x": "sales", "y": "profit", "z": "units"},
    "scatter_matrix": {"dimensions": ["sales", "profit", "units"], "color": "region"},
    "parallel_coordinates": {"dimensions": ["sales", "profit", "units"], "color": "rating"},
    "parallel_categories": {"dimensions": ["region", "category", "segment"]},
    "scatter_map": {"lat": "lat", "lon": "lon", "color": "region", "size": "units"},
    "line_map": {"lat": "lat", "lon": "lon"},
    "density_map": {"lat": "lat", "lon": "lon", "z": "sales"},
    "scatter_geo": {"lat": "lat", "lon": "lon", "color": "region"},
    "line_geo": {"lat": "lat", "lon": "lon"},
    "choropleth": {"locations": "state", "color": "sales"},
    "scatter_polar": {"r": "sales", "theta": "theta", "color": "region"},
    "line_polar": {"r": "sales", "theta": "theta"},
    "bar_polar": {"r": "sales", "theta": "theta", "color": "region"},
    "scatter_ternary": {"a": "a", "b": "b", "c": "c", "color": "region"},
    "line_ternary": {"a": "a", "b": "b", "c": "c"},
    "sankey": {"source": "source", "target": "target", "value": "flow"},
    "dumbbell": {"category": "label", "start": "before", "end": "after"},
}
