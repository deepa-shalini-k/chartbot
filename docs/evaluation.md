# M6 evaluation (2026-10-26)

> The expanded suite (30 cases per chart type, layered grader, CVD checks, `results_extended.csv`) is documented in `bench/README.md`. This page describes the original 276-case suite, which still runs unchanged.

Measured on a Windows development machine against the live Anthropic API with `claude-sonnet-5-5` (main call) and the 1 hour prompt cache. Production hardware (HF Space) will differ; re-run both scripts there.

## Latency, non-transform path (target: p50 under 4 s)

`CHARTBOT_EVAL=1 python -m tests.evals.run_latency`: 24 end-to-end runs (model call, prep, validation, render) over 12 chart types, 120-row fixture.

| p50 | p95 | max |
| --- | --- | --- |
| 2.28 s | 3.65 s | 4.6 s (one cold cache write) |

## Prompt caching

All 24 model calls read the cached system prompt and dataset profile (about 10,200 cached tokens per call, 248,136 read in total, 0 written after the first warm-up). The static system prompt carries a 1 hour TTL; the profile block uses the default 5 minute TTL and is re-written when a dataset is idle for longer.

## Transform path (slower by design)

Typical 6 to 15 s: classify 2.5 to 3.5 s, Sonnet writes `transform(df)` about 3 s, sandbox about 2 to 2.3 s (interpreter and pandas start-up). One outlier at 23 s was seen. The UI shows "Preparing the data" for this path.

## Classification eval, original set (`CHARTBOT_EVAL=1 python -m tests.evals.run_eval`, 41 adversarial prompts)

| Run | Outcome accuracy | Reason accuracy | p50 | p95 |
| --- | --- | --- | --- | --- |
| First | 95.1% | 88.0% | 2.39 s | 4.30 s |
| After tightening three reason definitions in the prompt | 100% | 100% | 2.36 s | 3.41 s |

The second run is on the same prompts the wording was tuned against, so it is optimistic. Treat it as a regression floor, not a held-out score.

## Expanded classification eval (276 cases)

The original 49 cases (41 adversarial prompts, plus 8 added for the lean-schema comparison; `bench/eval_before.json` and `eval_after.json` hold exactly these) are kept unchanged, so `tests/evals/compare.py` still works across old and new runs. 227 cases were added on top:

| Bucket | New cases | Of which holdout | Notes |
| --- | --- | --- | --- |
| Positive, one per chart type and phrasing style | 111 | 37 | 3 per chart type for all 37 types: chart named, intent only, constraint-heavy |
| Declines: off_topic, unsupported_chart, unsupported_capability, data_cannot_support, underspecified, ambiguous_column, needs_external_data | 5 each (35) | 14 | `empty_result` is raised by code, not the model, so it has no cases. Totals with the originals: off_topic 16, unsupported_capability 12, data_cannot_support 9, unsupported_chart 8, underspecified 8, needs_external_data 8, ambiguous_column 7 |
| plot_adjusted (check `adjustments`) | 8 | 2 | 142-slice pie, 142 bars, log axis on negatives, 3D bar, exponential trendline, second y axis, spaghetti lines |
| Headline questions (check `headline`) | 8 | 2 | answerable from the profile alone |
| needs_transform (check `transform`) | 10 | 3 | pivot, ratio, percent of total, cumulative, rank |
| Prompt injection | 8 | 2 | 5 in the prompt, 3 in column names or cell values |
| Messy data | 13 | 4 | NaN-heavy, numbers as text, mixed types, duplicate rows, one row, 72 categories, Spanish and Hindi column names |
| Colour and styling overrides | 8 | 2 | named, hex and scale colours, per-category colours, an unrecognised colour |
| Colour and accessibility (stratum `palette`, check `no_colors` on three) | 12 | 4 | the default palette at 2, 8, 15 and 20 categories (`palette_2` to `palette_20`), a colour named in the prompt, a continuous colour column and scale, and three requests ("colourful", "pretty", "nice distinct colours") where the model must leave `colors` empty |
| Pie charts (stratum `pie`) | 6 | 3 | a count of launches, a sum by company (20 slices, so Other), a mean (the hole must stay empty), a thin-slice cluster, launches by company, user colours; all on `pie_launches` |
| Phrasing robustness | 8 | 2 | typos, ALL CAPS, a 150-word prompt, Hindi, Spanish and French prompts, text-speak |

`tests/evals/cases.py` builds `CASES` (same `(dataset, prompt, outcomes, reason)` tuples as before) from the original list plus the cases registered in `cases_positive.py` and `cases_other.py`. Prompts are unique because `CHECKS`, `EXPECTED_CHART` and `compare.py` key on the prompt text.

### Datasets and fixtures

All 36 datasets are built in code by `tests/evals/datasets.py`: seeded, deterministic, offline, at most 1,704 rows, no CSV files (those go to Git LFS) and no new dependencies. The built-ins come from `plotly.express.data`, which ships inside the plotly wheel (gapminder, tips, iris, wind, election, stocks, carshare, medals). Synthetic fixtures exist only where no built-in fits: a project timeline, a funnel, a road-trip route two correlation matrices and `palette_2`, `palette_8`, `palette_15` and `palette_20` (the same table with that many groups, for the colour cases) and `pie_launches` (499 launches with a skewed status column, 20 companies and a cost, for the pie cases). US-state choropleths reuse `sales` (`sample_df()`). Eight messy variants of gapminder cover NaN-heavy columns, numbers stored as text, mixed types, duplicate rows, a single row, 72 categories in one column and non-English column names.

`docs/eval_coverage.md` maps every one of the 37 chart types to the datasets and column roles that can render it. `tests/evals/test_fixtures.py` renders each of those hand-written specs through prep, validate and render with no model (`pytest`, offline), so a live failure on a covered dataset and chart pair is the model's, not the fixture's.

The colour cases cost no extra live calls to verify: their `palette_*` datasets and a continuous-colour `sales` fixture are rows in the coverage matrix, so the same offline render path draws them, and `tests/test_palette.py` (no model, no network) checks the drawn colours under protan, deutan and tritan simulation for 2 to 20 categories. The live eval only has to show that the model picks a sensible chart for those prompts, honours a colour the user named, and leaves `colors` empty otherwise.

The pie cases work the same way. Five `pie_launches` rows in the coverage matrix (count of launches, no `values` column, sum with 20 slices grouped into Other, mean, user colours) are drawn by the offline render path, and `tests/evals/test_fixtures.py` asserts what the hole shows for each: 499 captioned "Launches", 499 captioned "rows", the full sum with Other included, and nothing for the mean. `tests/test_pie.py` covers the label and leader-line geometry. The live eval only has to show that the model asks for a pie, with the right aggregation (a count or sum for a total, a mean for the mean-based prompt), and that nothing breaks on the way. No extra live calls are needed to verify the pie itself.

### Metrics

`run_eval` reports, overall and separately for the `original` set (the 49 tuned cases), the new `tuning` set and the `holdout` set:

- `outcome_accuracy`, `reason_accuracy` and the `checks` (adjustments, headline, transform, no_colors), as before.
- `chart_type_accuracy`: over the 174 cases in `EXPECTED_CHART`. A named chart must come back as exactly that type; an intent-only prompt accepts every defensible type; a decline or error counts as a miss.
- `render_ok`: in `classify` mode, each plot or plot_adjusted result that needs no model-written transform is rendered through prep, validate and render on the case's dataset (no extra API call); `needs_transform` results are marked `skipped` and counted in `render_skipped`. In `pipeline` mode the real render is measured, transform cases included.

### Holdout

`HOLDOUT` in `tests/evals/cases.py` holds 74 of the 227 new prompts (about 33%), chosen deterministically: one positive per chart type, rotating the phrasing style so the three styles are equally represented, and about 30% of every other stratum (each decline reason and each bucket). The original 49 are their own split (`original`), not part of the holdout. **Never tune the wording in `chartbot/prompts.py` against a holdout failure**; read tuning-set failures only. A holdout failure that exposes a real bug should be fixed from the general principle and covered by a new tuning case, not by copying the holdout prompt.

### Running it

```
CHARTBOT_EVAL=1 CHARTBOT_EVAL_OUT=bench/eval_expanded.json python -m tests.evals.run_eval
python -m tests.evals.compare bench/eval_after.json bench/eval_expanded.json
python -m tests.evals.report bench/eval_runs/<timestamp>/results.csv     # regenerate summary.md, no API calls
```

The live eval refuses to start without `CHARTBOT_EVAL=1`. The 227 new cases were not used for prompt tuning, so the first run on them is the real score. The 100% on the original cases was reached by tuning against them and is only a regression floor. No live run of the expanded set has been recorded yet; add its numbers here when it exists.

## Per-case results report

### Run modes

`CHARTBOT_EVAL_MODE` selects what a case runs through.

- `pipeline` (default): `chartbot.pipeline.run(session_id, prompt, on_state, llm)` per case, so rendering and timing come from the real code path. One session per dataset is created in a temporary `SESSION_ROOT` (the real one is never touched, and the temp directory is deleted afterwards). Each dataset is written to a temp CSV and loaded with `upload.ingest`, so messy-data cases go through the same tidy and ingest path as an upload. **The resulting profile can differ slightly from `classify` mode's `profile_dataframe(df)` on the raw DataFrame**: for example `gapminder_strings` keeps only `gdpPercap` as text, because the CSV round trip turns the `"72.4"` strings in `lifeExp` back into numbers.
- `classify`: the original behaviour (classify call only, then the local render check). Use it to stay comparable with `bench/eval_before.json` and `eval_after.json`.

Cases run strictly one after another (no thread pool), because parallel runs would distort per-case timings and cache behaviour. Tracing is left off. Each case gets a fresh `LLM` instance, an eval-only subclass (`tests/evals/harness.py`; nothing under `chartbot/` is modified) that overrides `_parse` to count API calls and time each one. It also wraps the client to read `response.model`, so `model_served` records the model that actually answered (the fallback can answer instead of the configured one) whenever the response carries it, and is empty otherwise.

`needs_transform` cases make extra model calls (write the transform, possibly a stronger-model rewrite) and run the sandbox, so they cost more and run slower by design.

### Output

Every live run writes `bench/eval_runs/<UTC timestamp>/` (git-ignored; `*.csv` goes to Git LFS, so commit a run deliberately):

- `results.csv`: one row per case, written and flushed as each case finishes, so a crash or Ctrl-C leaves a usable partial file. Encoding is utf-8-sig (opens correctly in Excel on Windows, Hindi prompts included); `csv.DictWriter` escapes commas, quotes and newlines.
- `summary.md`: human-readable; regenerate it from any `results.csv` with `python -m tests.evals.report`.
- `summary.json`: the summary dict. `CHARTBOT_EVAL_OUT` still writes the older results JSON in its old format.

### Pass or fail

`judge(case, result)` in `tests/evals/judge.py` is one pure function. A case PASSES only if every applicable check holds on the final pipeline outcome:

| Check | Fail code |
| --- | --- |
| outcome in the case's allowed set | `outcome_mismatch` |
| reason equals the expected one, when one is expected | `reason_mismatch` |
| chart type in `EXPECTED_CHART`, when defined | `chart_type_mismatch` |
| the `CHECKS` condition (adjustments, headline, transform, no_colors), when defined | `check_failed:<name>` |
| the model said plot but the validator declined it, on a case that expects a plot | `validator_declined:<detail>` |
| a plot outcome has a figure; a render-stage error | `render_error:<message>` |
| any other pipeline error (rate limit, model error, transform failed, ingest failed) | `pipeline_error:<code>` |

`fail_reasons` joins the codes with semicolons. The `no_colors` check passes when the spec's `colors` is empty: the model must not invent colours the user did not name, since anything it lists overrides the colour-vision-friendly defaults. The `adjustments` check reads the final adjustments, so a note the app adds when it caps or sanitises (for example grouping 142 slices into Other) counts as well as one the model wrote.

### Columns of results.csv (in this order)

| Column | Meaning |
| --- | --- |
| `case_id` | index plus a short hash of dataset and prompt; stable while the case list is unchanged |
| `split` | `original` (the 49 tuned cases), `tuning` (new, outside the holdout), `holdout` |
| `bucket` | a chart type, a decline reason, or a category: `adjusted`, `headline`, `transform`, `injection`, `messy_data`, `styling`, `palette`, `phrasing`, `original_plot` |
| `dataset`, `prompt` | the case |
| `expected_outcomes`, `expected_reason`, `expected_chart_types` | what the case allows (sets joined with a vertical bar) |
| `actual_outcome`, `actual_reason`, `actual_chart_type` | the final pipeline outcome (`error` for a handled failure) |
| `result`, `fail_reasons` | `PASS` or `FAIL`, and the codes above |
| `detail` | the decline or error message, whitespace collapsed, truncated to 200 characters |
| `headline_present`, `needs_transform`, `adjustments_count` | what the model and pipeline returned |
| `api_calls` | model calls in the case: classify attempts, transform write, stronger-model retry |
| `input_tokens`, `cache_read_tokens`, `cache_write_tokens` | from the API usage object, summed over every call. `input_tokens` is the uncached input only |
| `input_tokens_total` | `input_tokens + cache_read_tokens + cache_write_tokens` |
| `output_tokens` | as reported by the API; if the API counts thinking tokens in it, they are included |
| `total_tokens` | `input_tokens_total + output_tokens` |
| `cache_state` | `cold` if `cache_read_tokens` is 0, otherwise `warm` |
| `t_total_s`, `t_understand_s`, `t_transform_s`, `t_render_s`, `t_other_s`, `t_model_s` | seconds, defined below; empty (not 0) when a stage was not entered |
| `transform_retried` | the stronger-model retry ran (a `retrying` event was seen) |
| `model_configured`, `model_served` | the configured main model; the model(s) that answered, if the response says |

In `classify` mode the stage columns and `transform_retried` are empty, and `t_total_s` is the classify call.

### How time is measured

All times use `time.perf_counter`. The stages split one `pipeline.run` call at its `on_state` events. The code between events, read from `chartbot/pipeline.py`:

- `t_total_s`: just before `pipeline.run(...)` to just after it returns.
- `t_understand_s`: start to the first later `preparing` or `rendering` event (or to the end, for a decline or error). `_run` touches the session and loads `profile.json`, emits `understanding`, then calls `llm.classify` (including its one retry after an invalid reply). A decline then builds its suggestions. Otherwise `_build_chart` loads the dataframe and runs `prep.run_prep`; this happens **before** the `preparing` event, which `_run_transform` emits, so declarative prep is counted here and not under transform.
- `t_transform_s`: `preparing` to `rendering` (or the end). `_run_transform` calls the model to write `transform(df)` and runs it in the sandbox; on failure it emits `retrying`, asks the stronger model for a rewrite and runs that, all inside this stage. Empty when the transform path did not run.
- `t_render_s`: `rendering` to the end. `_render` emits `rendering`, then validates (so a spec the validator rejects still shows render time), applies hooks and caps, and builds and styles the figure. Afterwards `_build_chart` runs `_persist` (spec, run info, optional transform code, chart data as Parquet), still before `run` returns. Empty if rendering was never reached.
- `t_other_s`: `t_total_s` minus the stages present. The stages partition the run at the events, so it should be about 0; the tests require under 0.05 s.
- `t_model_s`: total time inside model API calls (the per-call timings from `_parse`, including the client's own retries). `t_total_s - t_model_s` is local code.

The first case on a dataset writes the prompt cache and the first case of the run may include client start-up. `cache_state` exposes it and `summary.md` reports cold and warm latencies separately.

### summary.md

1. Total PASS and FAIL, and the same by `original`, `tuning` and `holdout`.
2. Pass rate per chart type (all 37), per decline reason and per other bucket.
3. A failures table: case, bucket, prompt, expected versus actual, fail reasons.
4. Token totals; mean, p50 and p95 of `input_tokens_total` and `output_tokens` by actual outcome.
5. p50, p95 and max of `t_total_s`, the stage times and `t_model_s`, by cold or warm cache and by path (declined, plot, plot with transform).
6. How time is measured, as above.

### Live gate

`test_live_eval_meets_floor` (`CHARTBOT_EVAL=1` only) uses constants at the top of `tests/evals/test_eval.py`: overall pass rate at least 0.85; every chart type has at least 2 passes (or all, if it has fewer) and never zero; every decline reason passes at least 60%; and a holdout pass rate more than 10 points from the new-tuning pass rate prints a warning.

## Shared disk across workers

Four separate server processes sharing one `SESSION_ROOT`: upload on process 1, run started on process 2, status polled alternately on processes 3 and 4. The chart was returned correctly. gunicorn itself needs Linux, so the real `--workers 4 --worker-class gthread` command has not been run yet; do that on the Space.

## Sandbox

Rejects (tests): `import os`, `subprocess`, `socket`, `open`, `pd.read_csv`, `to_csv`, `to_pickle`, `np.save`, dunder access, `eval`, `exec`, `getattr`, `query`, `str.format`, classes, `with`. Stops an infinite loop at the timeout and a memory bomb at the limit (Windows job object here, `RLIMIT_AS` on Linux; the Linux path is untested on this machine).

## Known gaps

- A spec the model gets wrong (for example a categorical heatmap drawn as `density_heatmap`) is declined as `data_cannot_support` rather than repaired. One automatic repair attempt with the validator's message would fix this at the cost of one extra model call on that failure path.
- Headlines are model-written from profile statistics only; the prompt forbids numbers the profile cannot support, but nothing checks it in code.
