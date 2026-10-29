# results.csv: frozen contract

Reference run: `bench/eval_runs/20261027T233251Z/results.csv` (copied to `bench/tests/fixtures/golden_report.csv`).
Writer: `ResultsWriter` and `make_row` in `tests/evals/harness.py` (the `COLUMNS` list is the source of truth; `make_row` asserts it).

## File
- Location: `bench/eval_runs/<UTC %Y%m%dT%H%M%SZ>/results.csv`, next to `summary.md` and `summary.json`. Folder is git-ignored; `*.csv` is Git LFS.
- Encoding UTF-8 with BOM (`utf-8-sig`). Delimiter `,`. Line endings CRLF (`\r\n`, csv module default; 277 lines = header + 276 rows).
- Quoting: `csv.QUOTE_MINIMAL` (fields with comma, quote or newline are quoted, quotes doubled). Multi-value sets are joined with `|`; fail codes with `;`.
- Rows are written and flushed one at a time, in case order.

## Columns (order matters)
| # | Column | Type | Format / missing |
|---|---|---|---|
| 1 | case_id | str | `<index:03d>-<sha1(dataset\nprompt)[:6]>` |
| 2 | split | str | original / tuning / holdout |
| 3 | bucket | str | chart type, decline reason, or category |
| 4-5 | dataset, prompt | str | |
| 6 | expected_outcomes | str | sorted, `\|`-joined |
| 7 | expected_reason | str | empty when none (208/276) |
| 8 | expected_chart_types | str | sorted, `\|`-joined; empty when not scored |
| 9-11 | actual_outcome, actual_reason, actual_chart_type | str | empty when not applicable |
| 12 | result | str | PASS / FAIL |
| 13 | fail_reasons | str | `;`-joined codes; empty on PASS |
| 14 | detail | str | whitespace collapsed, max 200 chars |
| 15-16 | headline_present, needs_transform | bool | lowercase `true` / `false` |
| 17-18 | adjustments_count, api_calls | int | |
| 19-24 | input_tokens, cache_read_tokens, cache_write_tokens, input_tokens_total, output_tokens, total_tokens | int | totals over every API call in the case |
| 25 | cache_state | str | `warm` if cache_read_tokens > 0 else `cold` |
| 26-31 | t_total_s, t_understand_s, t_transform_s, t_render_s, t_other_s, t_model_s | float | seconds, `f"{v:.3f}"`; empty (not 0) when a stage was not entered |
| 32 | transform_retried | bool | `true`/`false`; empty in classify mode |
| 33-34 | model_configured, model_served | str | served is `\|`-joined distinct models, may be empty |

Missing values are always the empty string. pandas dtypes on read: object for strings, bool for the two flags and transform_retried, int64 for counts and tokens, float64 for the t_* columns.

## How latency and tokens are measured
- Tokens: `LLM._parse` in `chartbot/llm.py` accumulates `usage` (input, cache read, cache creation, output) over every call. `EvalLLM` (harness.py) is a fresh instance per case; `_metrics` copies `llm.usage` into `Metrics`.
- `api_calls` and `t_model_s`: `EvalLLM._parse` wrapper counts calls and times each with `time.perf_counter`.
- `t_total_s`: `perf_counter` just before to just after `pipeline.run(...)` (`run_pipeline_case`). Stage split (`stage_times`) uses the `on_state` events: understand = start to first PREPARING/RENDERING; transform = PREPARING to RENDERING; render = RENDERING to end; other = remainder (about 0).
- Classify mode: stage columns empty, `t_total_s` is the classify call.
- Cases run strictly sequentially so timings and cache behaviour are not distorted.
