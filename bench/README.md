# bench: the ChaRtBot eval suite

```
bench/
  cases/dev/<chart_type>.yaml       23 dev cases per chart type          (format: CASE_FORMAT.md)
  cases/holdout/<chart_type>.yaml   7 holdout cases per chart type       (policy: HOLDOUT_POLICY.md)
  datasets/*.csv, generate.py       25 synthetic datasets, fixed seeds   (README.md lists columns and which charts they suit)
  tools/                            validate_cases, check_distinct, coverage_report, make_report
  tests/                            test_report_compat.py (results.csv is frozen), suite integrity, report generator
  eval_runs/<UTC timestamp>/        one folder per live run (git-ignored): results.csv, results_extended.csv, run_meta.json, summary.md/json
  reports/                          generated reports
  COVERAGE.md, REPORT_SCHEMA.md     generated coverage matrix; the frozen results.csv format
```
The runner, judge and layered grader live in `tests/evals/` (`run_eval.py`, `harness.py`, `judge.py`, `grader.py`, `cvdcheck.py`,
`extended.py`, `selection.py`). The 276 original cases stay in `tests/evals/cases*.py`, unchanged, and run as before (tagged `legacy`).

## Run it

A live run calls the Anthropic API, so it needs `CHARTBOT_EVAL=1`. Nothing below is run for you.

```bash
# 1. See what would run (no API, no env var)
python -m tests.evals.run_eval --dry-run --source suite --limit 10 --spread

# 2. First smoke test: 10 cases spread over 10 different chart types
CHARTBOT_EVAL=1 python -m tests.evals.run_eval --source suite --limit 10 --spread

# 3. The whole dev suite (legacy + new cases; holdout excluded)
CHARTBOT_EVAL=1 python -m tests.evals.run_eval

# 4. Holdout once, as its own run
CHARTBOT_EVAL=1 python -m tests.evals.run_eval --split holdout
```
On Windows PowerShell use `$env:CHARTBOT_EVAL = "1"` first.

| Option | Meaning |
| --- | --- |
| `--limit N` (or a bare `N`) | run only the first N selected cases |
| `--spread` | order the selection round-robin over chart types, so `--limit 10 --spread` touches 10 types |
| `--chart-type T`, `--difficulty D`, `--split S` | filters, repeatable. difficulty: easy, medium, hard, cvd, decline, legacy. split: original, tuning, dev, holdout |
| `--ids a,b,c` | exact case ids (runs them whatever their split) |
| `--source suite` / `legacy` | only the new cases / only the original 276 |
| `--include-holdout` | holdout is skipped unless asked for |
| `--rerun-failed path/to/results.csv` | only the cases that FAILED in an earlier run |
| `--repeat 3` | run every case 3 times back to back to measure flakiness (3x the cost) |
| `--llm-judge` | also score decline messages with the LLM rubric (one extra call per decline case) |
| `--dry-run` | list the selection and stop |

Cases always run one after another. Parallel calls would distort the per-case latency and cache numbers that `results.csv` records, so there is no
parallel mode. A full run takes roughly 2.5 s per case on the plot path (about 1,400 cases is on the order of an hour), more with transforms.

## Reading the two CSVs

`results.csv` is the frozen format (see `REPORT_SCHEMA.md`): one row per case with the outcome, PASS/FAIL, `fail_reasons`, latency, tokens.
For cases from `bench/cases`, PASS also requires the layered grader to pass, and a failing layer is appended to `fail_reasons` as
`layer:<name>:<detail>`.

`results_extended.csv` has the same `case_id` and one row per case with everything new:
`origin` (suite/legacy), `chart_type`, `difficulty`, `signature`, `tags`, `tests`, `strict_result`, `failure_layer` (execution, figure,
chart_type, mapping, numbers, formatting), one `layer_N_*` column per layer (`pass`, `fail`, `na`), `cvd_result`, `reference_result`
(figure numbers vs the pandas reference), LLM-judge scores (empty unless `--llm-judge`), and flakiness (`n_runs`, `n_pass`, `consistency`, `flaky`,
`run_results`). With `--repeat`, `results.csv` holds the first run of each case and the sidecar the consistency. Join them on `case_id`.
`run_meta.json` records the model, prompt version (hash of the system prompt), git SHA and the run options.

## Make the report

```bash
python -m bench.tools.make_report bench/eval_runs/<dev run> --holdout-run bench/eval_runs/<holdout run> --compare bench/eval_runs/20261027T233251Z
```
writes `bench/reports/<date>-baseline.md`: pass rate overall, by chart type, by difficulty and by failure layer; the dev vs holdout gap; the top
failure patterns with example ids; decline precision/recall; CVD compliance; latency and token totals against the earlier run; flaky cases. The
holdout section is aggregate only.

## Add a case

1. Pick the chart type's file under `bench/cases/dev/` (or `holdout/`, only to replace a retired holdout case).
2. Copy a case of the same difficulty from `imshow.yaml`, change the fields (`CASE_FORMAT.md` explains each one). Success cases need a
   `reference`/`compare` (or structural expectations) and an `example` ideal answer; declines need `reasons` and `message_regex`.
3. `python -m bench.tools.validate_cases --chart-type <t>` (schema, columns exist, reference runs, the example renders and passes its own case).
4. `python -m bench.tools.check_distinct` (unique signature, no near-duplicate prompt or spec).
5. `python -m bench.tools.coverage_report` to refresh `COVERAGE.md`.
These checks also run in `pytest` (`bench/tests/test_suite_integrity.py`), pre-commit and the `evals-lint` GitHub workflow.

## Guard rails
- `python -m pytest bench/tests` must stay green: it runs the runner on a stub model and compares `results.csv` with `tests/fixtures/golden_report.csv`
  (header and order, dtypes, number formats, encoding, populated latency and token columns).
- Holdout: read `HOLDOUT_POLICY.md` before touching `chartbot/prompts.py`.
- Datasets: regenerate with `python -m bench.datasets.generate`; never edit a CSV by hand.

## Known limits (read before trusting a single result)
- Success cases were validated offline only: each carries an `example` ideal answer that renders through the app's own prep and recipes and passes the
  case's own checks. No live run has been made, so some expectations about what the model will do are untested.
- Examples run on the raw `read_csv` frame; the live app runs the tidied frame (dates become datetimes, `$` and `%` text becomes numbers). Examples avoid
  date comparisons in prep for that reason. `upload.tidy` also swaps day and month on ambiguous `dd/mm/YYYY` strings, so month-level cases on
  `messy_sales.invoice_date` were left out.
- The grader compares sorted values, so row order (sorted lines, time order on `line_*`) is checked only where a case uses `axis_order`.
  `nbins`, `barmode` and bar order direction cannot be graded.
- `off_topic` declines show a fixed template, not the model's detail, so their `message_regex` can only match generic wording.
- Cases that ask for red/green or rainbow colours (their notes say so) are expected to fail the CVD check if the app honours the literal request.
- Some declines may legitimately be answered with `plot_adjusted` (for example `ecdf-decline-002`, `box-decline-004`, `line_3d-decline-004`,
  `scatter_3d-decline-001`); treat those as lower confidence.
- App problems found while writing cases (not fixed, per scope): `line_3d` raises `RecipeError` with more than about 6 colour categories;
  `parallel_categories` fails on a small-integer colour column; `choropleth` turns integer measures with 12 or fewer values into categories.
