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

## Classification eval (`CHARTBOT_EVAL=1 python -m tests.evals.run_eval`, 41 adversarial prompts)

| Run | Outcome accuracy | Reason accuracy | p50 | p95 |
| --- | --- | --- | --- | --- |
| First | 95.1% | 88.0% | 2.39 s | 4.30 s |
| After tightening three reason definitions in the prompt | 100% | 100% | 2.36 s | 3.41 s |

The second run is on the same prompts the wording was tuned against, so it is optimistic. Treat it as a regression floor, not a held-out score.

## Shared disk across workers

Four separate server processes sharing one `SESSION_ROOT`: upload on process 1, run started on process 2, status polled alternately on processes 3 and 4. The chart was returned correctly. gunicorn itself needs Linux, so the real `--workers 4 --worker-class gthread` command has not been run yet; do that on the Space.

## Sandbox

Rejects (tests): `import os`, `subprocess`, `socket`, `open`, `pd.read_csv`, `to_csv`, `to_pickle`, `np.save`, dunder access, `eval`, `exec`, `getattr`, `query`, `str.format`, classes, `with`. Stops an infinite loop at the timeout and a memory bomb at the limit (Windows job object here, `RLIMIT_AS` on Linux; the Linux path is untested on this machine).

## Known gaps

- A spec the model gets wrong (for example a categorical heatmap drawn as `density_heatmap`) is declined as `data_cannot_support` rather than repaired. One automatic repair attempt with the validator's message would fix this at the cost of one extra model call on that failure path.
- Headlines are model-written from profile statistics only; the prompt forbids numbers the profile cannot support, but nothing checks it in code.
