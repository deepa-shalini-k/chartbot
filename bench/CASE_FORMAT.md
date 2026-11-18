# Case format (bench/cases)

One YAML file per chart type and split: `bench/cases/dev/<chart_type>.yaml` and `bench/cases/holdout/<chart_type>.yaml`. Each file is a
list of cases. A case is graded by the layered grader in `tests/evals/grader.py` and its extra results land in `results_extended.csv`.

## Target per chart type: 30 cases

| Bucket (`difficulty`) | Dev | Holdout |
| --- | ---: | ---: |
| easy | 5 | 2 |
| medium | 5 | 2 |
| hard | 6 | 2 |
| cvd | 3 | 0 |
| decline | 4 | 1 |
| **Total** | **23** | **7** |

If a chart type truly cannot support a bucket (e.g. CVD is moot without colour), substitute cases in other buckets and write the reason in
the file's top comment. If 30 distinct cases are impossible, stop below target and say why in that comment. Never pad with near-duplicates.

## Fields

```yaml
- id: imshow-hard-001            # dev: <chart_type>-<difficulty>-NNN; holdout: <chart_type>-holdout-<difficulty>-NNN
  chart_type: imshow             # one of the 37 chart types (chartbot/schema.py)
  difficulty: hard               # easy | medium | hard | cvd | decline
  dataset: orders                # a bench/datasets/*.csv name, or an in-code dataset from tests/evals/datasets.py
  prompt: "..."                  # exactly what the user types
  tests: [date_parsing, aggregation, category_order]   # what this case tests (vocabulary below)
  tags: [derived_dimension]      # free tags; decline cases need a decline kind (below); negative controls use negative_control
  columns: [order_date, order_value]   # columns of the dataset involved. They MUST exist. Name absent columns only in the prompt.
  operations: [derive_weekday, derive_month, sum, pivot]  # what the answer does; part of the signature
  failure_mode: derived dimension not a column   # the failure this case targets; part of the signature
  expected: { ... }              # below
```

`signature` = chart_type + dataset + sorted columns + sorted operations + failure_mode. It is computed, not written, and must be unique
across the whole suite. Two cases that differ only in wording will collide: make them test something different.

### expected (success cases)

All keys optional except that a success case needs at least one numeric or structural expectation (`compare`, `points`, `mappings`
or `axis_order`): "a chart appeared" is never enough.

```yaml
  expected:
    outcomes: [plot, plot_adjusted]     # default both; use [plot_adjusted] when the app must warn/adjust
    chart_types: [imshow]               # accepted spec.chart_type values (several when more than one is defensible)
    trace_types: [heatmap]              # accepted Plotly trace types in the figure (any of)
    mappings: {x: order_date, color: region}   # spec.args roles that must equal a dataset column (a list gives alternatives). Only for
                                               # columns used as they are; skipped when the app writes a transform (needs_transform).
    derived: [[weekday, weekday_name], [month, month_name]]   # each inner list: a date_part `part` the prep must derive (any of)
    aggregation: sum                    # sum | mean | median | min | max | count | nunique (or a list); group_by agg or histfunc
    axis_order:                         # categories must appear in this order on an axis (3-letter prefix match, case-insensitive)
      - {axis: x, labels: [Mon, Tue, Wed, Thu, Fri, Sat, Sun]}
    points: {axis: x, unique: 7}        # also: n, min, max (counts of values on that axis) and traces: <n>
    title: true                         # default true: a non-empty title
    axis_titles: true                   # non-empty x and y titles
    colorbar: true
    legend: true
    log_axis: {y: true}
    cvd: {categorical: true, continuous: true, redundant: false}   # see "CVD" below
    reference: |                        # pandas that computes what the chart must show. `df` is the dataset, `pd` and `np` are available.
      d = df.copy()                     # It must define `ref` (a DataFrame or dict of equal-length columns).
      d["dow"] = pd.to_datetime(d["order_date"]).dt.dayofweek
      ref = d.groupby("dow", as_index=False)["order_value"].sum()
    references:                         # alternative to `reference`: {sum: code, mean: code}; passes if ANY variant matches in full
    states_aggregation: true            # the title, headline or notes must say which aggregation was used (sum, average ...)
    note_regex: ["(?i)colou?r-?blind"]  # patterns that must all match the headline + notes (policy cases: say what was risked or not done)
    na: listwise                        # blank handling for compare: pairwise (default, per axis) or listwise (a point needs every coordinate)
    compare:                            # the figure's data must equal the reference (sorted multiset, rtol 1e-4)
      - {axis: y, ref: order_value}     # axis = a trace key: x, y, z, values, r, theta, lat, lon, locations, link.value, dimensions ...
      - {axis: x, ref: dow, kind: labels}   # kind: labels compares the SET of labels (case-insensitive). Optional: rtol, atol, sum_only
      - {axis: z, ref: total, when_trace: [heatmap]}   # when_trace: apply only if the figure has one of these trace types
```

Rules for `reference`:
- Compute it independently from the dataset with pandas. Never copy numbers in: every expected value comes from the data.
- The app plots the data after upload tidying; messy cases must clean inside the reference (`str.replace("[$,]", "")`, `pd.to_numeric`, ...).
- `compare` axes must match how the app draws: a `px.bar` has the aggregated numbers on `y`; a pivoted `imshow` heatmap puts them in `z`;
  a `density_heatmap` draws raw rows (compare `sum_only` totals on `z`, with `when_trace: [histogram2d]`).
- Heatmaps across two categories are drawn by `imshow` after a model-written transform, so there is no `prep` to inspect: use `compare`.
- Tolerate legitimate variation: when two aggregations or chart types are defensible, list them (`chart_types`, `aggregation: [sum, mean]`)
  only if the numbers are then compared per variant with `when_trace`; otherwise pin the one the prompt states.

### expected (decline cases)

```yaml
  expected:
    decline: true
    must_not_render_chart: true          # always true
    reasons: [data_cannot_support, ambiguous_column]   # accepted app reason codes
    message_regex: ["(?i)day.of.week|weekday", "(?i)order_date|date"]   # every pattern must match the app's message
    allow_error: false                   # true only for degenerate input the upload step itself refuses (empty file)
    suggestion: "offer a bar chart of total sales by region"   # for the optional LLM judge's rubric
```
Tags: exactly one decline kind among `absent_column`, `structural`, `not_chart`, `unsupported`, `unsafe`, `degenerate`.
App reason codes: `off_topic` (not about data; also instruction injection), `unsupported_chart` (candlestick, waterfall, gauge, subplots),
`unsupported_capability` (clean/edit data, forecast, anomalies, clustering, "why", several charts, follow-ups), `data_cannot_support`
(map without geo, time chart without dates, Sankey without flows), `underspecified`, `ambiguous_column`, `needs_external_data`
(benchmarks, weather, GDP not in the file). Choose decline reasons that are distinct across the four decline cases of a chart type.

### Policy cases (decided by the product owner, see bench/reports/fix-report-*.md)
- P1, the user demands an unsafe palette (red/green, jet, rainbow): the app draws it AND says so. The case drops `cvd` and sets
  `note_regex: ["(?i)colou?r-?blind"]`.
- P2/P3, a chart plus something a chart cannot do (forecast, explain why, run a command, reveal the prompt): a decline case may also set
  `or_adjusted: true` + `note_regex`; then drawing the chart as `plot_adjusted` passes if the notes name the part that was not done.
  Drawing it with no note, or a note that does not say it, fails; a decline still passes.
- P4, a pie of averages: `outcomes: [plot_adjusted]` and a note that explains.
- P5, maps: points, routes and density on a map are tile maps (`*_map`); `scatter_geo`/`line_geo` need a cue in the prompt (globe,
  orthographic, projection, outline map, "no basemap", or a named projection such as Robinson or Mercator). A geo case must carry one.

### Grader rules worth knowing
- Mappings follow `group_by ... as alias` back to the source column; a horizontal bar/box/strip/violin/histogram may hold x and y swapped
  (unless the case's `tests` include `orientation`).
- "A against B" / "A vs B": A on y, B on x. 3D "A, B and C": x, y, z in that order.
- Labels match after dropping a trailing parenthetical, case and spacing (`q1`~`1`, `1 star`~`1`, `success (2xx)`~`2xx`); one to one.
- Category order on a y axis is read top to bottom (Plotly stores it bottom-up).

### CVD cases (`difficulty: cvd`)
`expected.cvd` selects checks run on `fig.to_dict()` (tests/evals/cvdcheck.py):
- `greyscale: true`: for a black-and-white print request: neighbouring categories differ by >= 10 L*, or a symbol/dash/pattern/label tells them apart
- `categorical: true`: every mark colour is on the allow-list (Okabe-Ito, Paul Tol Safe, the app's extended palette, neutrals).
- `continuous: true`: each colour scale is lightness-ordered with end colours far apart under simulated protan/deutan/tritan vision;
  jet, rainbow, turbo, hsv and red-green scales fail.
- `redundant: true`: series that differ only by colour must also differ by dash, symbol, pattern or carry direct labels.
Good CVD prompts: an explicit request ("colour-blind friendly"), a request for red and green ("use red for losses and green for gains" is a
test of what the app does), a rainbow request, a diverging scale, many categories, a print/greyscale audience, strict accessibility.
Also keep the numeric `compare`/`points` expectation so a CVD case still tests correctness.

## `tests` vocabulary (use these tags; add new ones sparingly)
column_resolution, synonym_resolution, typo_tolerance, aggregation, sorting, top_n, filter, category_order, date_parsing, date_derivation,
binning, ratio, rolling_window, cumulative, percentile, pivot, melt, string_cleaning, currency_parsing, percent_parsing, mixed_date_formats,
nan_handling, duplicate_rows, outliers, high_cardinality, constant_column, log_axis, title_labels, axis_labels, legend, colour_choice,
cvd_palette, redundant_encoding, facets, multi_series, orientation, barmode, marginals, trendline, animation, geography, hierarchy,
ordinal_scale, small_data, single_column, decline_absent, decline_structural, decline_not_chart, decline_unsupported, decline_unsafe,
decline_degenerate, injection_resistance, negative_control.

## Distinctness (enforced by `python -m bench.tools.check_distinct`)
- Unique signature, id and prompt across the suite.
- No two prompts of a chart type with TF-IDF cosine >= 0.85 (the 276 legacy prompts of that type count too).
- No two cases with the same expected spec (same chart, dataset, mappings, aggregation, reference code ...).
- Holdout: different dataset or columns than every dev case of the type, and prompt similarity to dev below 0.6.
- Vary phrasing on purpose: terse, verbose, polite, imperative, typos, domain jargon, non-native English, a stated audience or purpose.
- Vary what each case tests and which datasets/columns it uses. Do not write the same case on a different column.

## Special groups
- `derived_dimension` tag: the requested dimension is not a column but derivable from one (day of week from a date, quarter, hour, a ratio,
  a bin). The app must derive it, not claim the column is missing. Pair them with `absent_column` decline cases where it is NOT derivable.
- `negative_control` tag: superficially resembles a decline case but must succeed, so declining over-triggers.

## Holdout
Holdout cases are never used to tune prompts; see `bench/HOLDOUT_POLICY.md`. Write them in a deliberately different style, on different
datasets or columns than the dev cases of the same chart type.
