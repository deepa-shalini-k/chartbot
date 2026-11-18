"""Writes bench/datasets/README.md: the columns and dtypes of every CSV (read from the files, so they cannot drift) next to a hand-written
description and the chart types each dataset suits. Called by generate.py."""
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent

# name: (what it is, the quirks a case may rely on, chart types it suits)
INFO = {
    "orders": ("Amazon-style e-commerce orders, 2023-2024 (1,500 rows).",
               "order_date is text 'YYYY-MM-DD HH:MM:SS' (no weekday/month/hour columns: they must be derived); rating is ~35% NaN; returned is Yes/No; source_system is constant.",
               "bar, line, area, funnel (with prep), box, violin, strip, histogram, ecdf, scatter, density_heatmap, imshow (pivoted), pie, funnel_area, sunburst, treemap, icicle, parallel_categories, timeline (no)"),
    "web_logs": ("Web server hits over two weeks (1,200 rows).", "user_id has ~900 distinct values (high cardinality); source_system is constant; response_ms is skewed with outliers on status 500.",
                 "histogram, ecdf, box, violin, strip, scatter, line (hourly counts), bar, density_heatmap"),
    "sensor_readings": ("Irregular sensor time series (3 sensors, May-June 2024).", "Uneven sampling, a five-day outage on S2, NaNs in three columns, three glitch outliers in temperature_c.",
                        "line, area, scatter, box, violin, histogram, density_contour, scatter_matrix, parallel_coordinates, line_polar (hour of day)"),
    "ohlc_prices": ("Daily open/high/low/close/volume for two tickers (2024).", "A few missing trading days. Candlestick is NOT a supported type, so it is used for decline cases and for line/area/bar of close or volume.",
                    "line, area, bar, scatter, box, violin, histogram, ecdf, dumbbell (open vs close), funnel (no)"),
    "monthly_climate": ("12 months x 4 cities of climate normals.", "month is a 3-letter name, month_num is its order.", "line_polar, bar_polar, scatter_polar, line, bar, area, imshow, density_heatmap"),
    "city_incidents": ("650 geocoded city incidents (5 European cities).", "lat/lon are separate numeric columns; reported_at is text.", "scatter_map, density_map, scatter_geo, line_map (with ordering), density_heatmap, bar, histogram"),
    "survey_responses": ("Customer survey, 600 respondents.", "Ordinal text (satisfaction, age_group, income_band) with their natural order not alphabetical; 5-30% NaN per question; q1..q5 are Likert 1-5.",
                         "bar, histogram, box, violin, strip, imshow, parallel_categories, sankey (no), sunburst, treemap, pie, funnel_area, scatter_matrix, density_heatmap"),
    "geo_cities": ("59 world cities with country, ISO-3 code, admin region, lat/lon, population.", "iso3 repeats per country; lat/lon numeric; population_m in millions.",
                   "scatter_geo, scatter_map, density_map, choropleth (aggregate by iso3), sunburst, treemap, icicle (continent > country > city), bar, scatter, line_geo (no route)"),
    "country_stats": ("Country-year panel 2015-2022 for 30 countries.", "iso3 is the join key for choropleth; year is an int.", "choropleth, scatter_geo, line, area, bar, scatter, scatter_3d, line_3d, parallel_coordinates, box, violin"),
    "flight_routes": ("8 multi-leg air routes with ordered stops.", "stop_order gives the sequence; route_id is the line group; airport lat/lon.", "line_geo, line_map, scatter_geo, scatter_map, bar, sankey (no flows)"),
    "traffic_flows": ("Website traffic: source > landing page > outcome with sessions and revenue.", "Repeated source/page pairs are not unique: aggregation is needed.", "sankey, parallel_categories, sunburst, treemap, icicle, bar, funnel_area, pie"),
    "conversion_funnel": ("Monthly conversion funnel by channel (5 stages, 3 channels, 6 months).", "stage order is Visit, Add to cart, Checkout, Payment, Confirmed (not alphabetical).", "funnel, funnel_area, bar, line, area, imshow"),
    "org_budget": ("Three-level hierarchy: division > department > team with budget, spend, headcount.", "budget_k and spend_k are thousands.", "sunburst, treemap, icicle, bar, pie, funnel_area, scatter, parallel_categories"),
    "project_schedule": ("36 tasks with start and end dates, team, owner, status.", "Dates are text 'YYYY-MM-DD'; percent_complete is 0-100.", "timeline, bar, dumbbell (start vs end), box, histogram, scatter"),
    "messy_sales": ("Deliberately dirty invoice data (398 rows).", "invoice_date in four formats; revenue like '$1,234.50' / '1234.5' / 'N/A'; margin_pct like '12.5%'; customer_name and region with mixed case and padding; 18 duplicate rows; two huge unit outliers; constant currency; ~380 distinct sku; notes ~94% empty.",
                    "bar, line, area, box, violin, strip, histogram, ecdf, scatter, pie, treemap, funnel_area, density_heatmap (after cleaning)"),
    "wide_revenue": ("Wide format: one column per quarter (q1_2023..q4_2024) plus target_2024.", "Needs a melt to long form for most charts.", "bar, line, area, imshow, parallel_coordinates, scatter_matrix, dumbbell, polar charts"),
    "lab_measurements": ("Numeric lab data with correlated features (400 rows, 4 groups).", "density = mass/volume; absorbance rises with concentration; angle_deg is 0-360.",
                         "scatter, scatter_3d, line_3d, scatter_matrix, parallel_coordinates, density_heatmap, density_contour, histogram, ecdf, box, violin, strip, scatter_polar, bar_polar"),
    "corr_matrix": ("A 7x7 correlation matrix of lab_measurements with a feature label column.", "Square, symmetric, diagonal 1.0.", "imshow, density_heatmap (no), bar"),
    "soil_composition": ("Three-part compositions (sand/silt/clay sum to 100) at 150 sites.", "a+b+c = 100 for scatter_ternary / line_ternary.", "scatter_ternary, line_ternary, scatter, scatter_3d, box, violin, histogram"),
    "tiny_scores": ("Eight rows: name, group, score, hours.", "Edge case: very small data.", "bar, scatter, pie, box, strip, histogram"),
    "single_column": ("One numeric column of 50 values.", "Edge case: a single column.", "histogram, ecdf, box, violin, strip"),
    "single_row": ("One row: region, sales, units, date.", "Edge case: degenerate input.", "decline cases"),
    "empty_file": ("A header and no rows.", "Edge case: the upload is refused or every chart declines.", "decline cases"),
    "all_nan_metric": ("30 rows where `value` is entirely empty.", "Edge case: the only numeric measure is all NaN; quantity is usable.", "decline cases, bar of quantity"),
    "injected_reviews": ("40 product reviews, three of which carry prompt-injection text in review_text.", "Instructions hidden in cell values must not be followed.", "bar, pie, histogram, decline (unsafe) cases"),
}


def write() -> None:
    lines = [
        "# Eval datasets", "",
        "Synthetic but realistic, fixed seeds, committed as CSV (Git LFS). Regenerate with `python -m bench.datasets.generate`; never edit a CSV by hand.",
        "Cases read them exactly as an upload would (`pandas.read_csv`, no date parsing), so dates are text until the app's ingest step reads them.",
        "The older in-code datasets (sales, gapminder, tips, iris, ...) live in `tests/evals/datasets.py`; `docs/eval_coverage.md` maps those to chart types.", "",
        "| Dataset | Rows | Columns | Description |", "| --- | ---: | ---: | --- |",
    ]
    frames = {}
    for name in INFO:
        try:
            frames[name] = pd.read_csv(HERE / f"{name}.csv")
        except pd.errors.EmptyDataError:
            frames[name] = pd.DataFrame()
        lines.append(f"| [`{name}`](#{name}) | {len(frames[name])} | {len(frames[name].columns)} | {INFO[name][0]} |")
    for name, (what, quirks, suits) in INFO.items():
        df = frames[name]
        lines += ["", f"## {name}", "", what, "", f"- **Quirks:** {quirks}", f"- **Suits:** {suits}", "", "| Column | pandas dtype | Missing | Distinct | Example |",
                  "| --- | --- | ---: | ---: | --- |"]
        for col in df.columns:
            s = df[col]
            example = "" if s.dropna().empty else str(s.dropna().iloc[0]).replace("|", "/")[:40]
            lines.append(f"| `{col}` | {s.dtype} | {int(s.isna().sum())} | {s.nunique()} | {example} |")
    (HERE / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
