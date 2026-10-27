# M6 evaluation (2026-10-26)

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

## Expanded classification eval (258 cases)

The original 49 cases (41 adversarial prompts, plus 8 added for the lean-schema comparison; `bench/eval_before.json` and `eval_after.json` hold exactly these) are kept unchanged, so `tests/evals/compare.py` still works across old and new runs. 209 cases were added on top:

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
| Phrasing robustness | 8 | 2 | typos, ALL CAPS, a 150-word prompt, Hindi, Spanish and French prompts, text-speak |

`tests/evals/cases.py` builds `CASES` (same `(dataset, prompt, outcomes, reason)` tuples as before) from the original list plus the cases registered in `cases_positive.py` and `cases_other.py`. Prompts are unique because `CHECKS`, `EXPECTED_CHART` and `compare.py` key on the prompt text.

### Datasets and fixtures

All 31 datasets are built in code by `tests/evals/datasets.py`: seeded, deterministic, offline, at most 1,704 rows, no CSV files (those go to Git LFS) and no new dependencies. The built-ins come from `plotly.express.data`, which ships inside the plotly wheel (gapminder, tips, iris, wind, election, stocks, carshare, medals). Synthetic fixtures exist only where no built-in fits: a project timeline, a funnel, a road-trip route and two correlation matrices. US-state choropleths reuse `sales` (`sample_df()`). Eight messy variants of gapminder cover NaN-heavy columns, numbers stored as text, mixed types, duplicate rows, a single row, 72 categories in one column and non-English column names.

`docs/eval_coverage.md` maps every one of the 37 chart types to the datasets and column roles that can render it. `tests/evals/test_fixtures.py` renders each of those hand-written specs through prep, validate and render with no model (`pytest`, offline), so a live failure on a covered dataset and chart pair is the model's, not the fixture's.

### Metrics

`run_eval` reports, overall and separately for the tuning set and the holdout set:

- `outcome_accuracy`, `reason_accuracy` and the `checks` (adjustments, headline, transform), as before.
- `chart_type_accuracy`: over the 156 cases in `EXPECTED_CHART`. A named chart must come back as exactly that type; an intent-only prompt accepts every defensible type; a decline or error counts as a miss.
- `render_ok`: for each plot or plot_adjusted result that needs no model-written transform, the returned spec is rendered through prep, validate and render on the case's dataset. No extra API call. `needs_transform` results are marked `skipped` (rendering them needs more model calls) and counted in `render_skipped`.

### Holdout

`HOLDOUT` in `tests/evals/cases.py` holds 68 of the 209 new prompts (about 33%), chosen deterministically: one positive per chart type, rotating the phrasing style so the three styles are equally represented, and about 30% of every other stratum (each decline reason and each bucket). The original 49 are all tuning. **Never tune the wording in `chartbot/prompts.py` against a holdout failure**; read tuning-set failures only. A holdout failure that exposes a real bug should be fixed from the general principle and covered by a new tuning case, not by copying the holdout prompt.

### Running it

```
CHARTBOT_EVAL=1 CHARTBOT_EVAL_OUT=bench/eval_expanded.json python -m tests.evals.run_eval
python -m tests.evals.compare bench/eval_after.json bench/eval_expanded.json
```

The live eval refuses to start without `CHARTBOT_EVAL=1`. The 209 new cases were not used for prompt tuning, so the first run on them is the real score. The 100% on the original cases was reached by tuning against them and is only a regression floor. No live run of the expanded set has been recorded yet; add its numbers here when it exists.

## Shared disk across workers

Four separate server processes sharing one `SESSION_ROOT`: upload on process 1, run started on process 2, status polled alternately on processes 3 and 4. The chart was returned correctly. gunicorn itself needs Linux, so the real `--workers 4 --worker-class gthread` command has not been run yet; do that on the Space.

## Sandbox

Rejects (tests): `import os`, `subprocess`, `socket`, `open`, `pd.read_csv`, `to_csv`, `to_pickle`, `np.save`, dunder access, `eval`, `exec`, `getattr`, `query`, `str.format`, classes, `with`. Stops an infinite loop at the timeout and a memory bomb at the limit (Windows job object here, `RLIMIT_AS` on Linux; the Linux path is untested on this machine).

## Known gaps

- A spec the model gets wrong (for example a categorical heatmap drawn as `density_heatmap`) is declined as `data_cannot_support` rather than repaired. One automatic repair attempt with the validator's message would fix this at the cost of one extra model call on that failure path.
- Headlines are model-written from profile statistics only; the prompt forbids numbers the profile cannot support, but nothing checks it in code.
