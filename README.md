---
title: ChaRtBot
emoji: 📊
sdk: docker
app_file: app.py
pinned: true
---

# ChaRtBot 📊

**Upload your data, describe the chart, and voila!**

ChaRtBot turns one CSV and one prompt into one interactive Plotly chart. The model writes a small JSON *spec*; tested recipe code draws it. You can then edit the spec and redraw instantly, with no further AI call.

## What is ChaRtBot?

ChaRtBot is deliberately not a chat. You attach exactly one CSV (up to 100 MB) and write one request. The result is either a chart or a clear explanation of why no honest chart can be made, with up to three clickable suggestions that are checked against your data so they work.

### Key features

- **Fast common path**: one structured model call, no generated code and no fix-up loop. Aggregation that the spec can express (filter, group, top N, date parts, sort) runs in plain pandas.
- **Every chart is built by tested code**: all Plotly Express chart types, plus Sankey and dumbbell. Quality does not depend on the model remembering Plotly details.
- **Honest outcomes**: a chart, a chart with a list of adjustments (for example "80 categories shown as the top 15 plus Other"), or a decline with a reason.
- **Edit without waiting**: change chart type, columns, colours, title and labels with form controls, or edit the full spec as JSON. Edits are validated and redrawn with no model call.
- **Colour-vision-friendly by default**: Okabe-Ito and Safe palettes, Viridis, RdBu. Colours you name always win.
- **Safe transforms**: when a request needs more than the declarative steps, the model writes a pandas function that runs in a sandboxed subprocess (timeout, memory limit, pandas and numpy only).
- **Export**: download the interactive chart as HTML, or the spec as JSON.

## How it works

1. **Upload**: the CSV streams to the server with a progress bar, is converted to Parquet, and a full-dataset profile is computed (types, nulls, ranges, top values, geographic and date columns, first rows).
2. **Prompt**: the prompt and the profile (never the whole file) go to Claude Sonnet 5.5 in one structured call, which returns a chart spec or a decline.
3. **Prepare**: declarative `prep` steps run in pandas. If they cannot express the request, Sonnet writes `transform(df)`, which runs in the sandbox; if it fails, Claude Opus 5.5 rewrites it once.
4. **Render**: the spec is validated against the data (columns exist, types fit, caps hold) and drawn by deterministic recipes.
5. **Edit**: the spec editor re-validates and redraws locally.

Processing states (Uploading, Reading your data, Understanding your request, Preparing the data, Retrying with a stronger model, Rendering) are shown only when the pipeline actually enters that stage.

## Project layout

```
app.py                  Dash UI (a thin layer over the pipeline)
assets/upload.js        Browser-side streaming upload with a real progress bar
chartbot/
  config.py             Every tunable: upload limit, caps, models, timeouts (env-overridable)
  upload.py, session.py Streaming Flask upload route, CSV sniffing and tidy-up, Parquet, per-session store (1 hour TTL)
  profiler.py           Full-dataset profile as JSON
  schema.py             Chart spec, prep steps, response envelope, and the compact wire format the model returns
  prompts.py, llm.py    Cached system prompt, structured calls, friendly API errors
  prep.py               Declarative data steps
  sandbox.py, sandbox_runner.py   Sandboxed model-written transforms
  validate.py           Spec vs dataframe checks (same code for model specs and user edits)
  theme.py, recipes/    Palettes, dispatcher over Plotly Express, hooks, caps, Sankey and dumbbell
  pipeline.py, jobs.py  The whole run, and the background runner behind the live status
  editor.py             Spec editor logic
tests/                  pytest suite (unit, callback and optional live eval)
```

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `API_KEY` (or `ANTHROPIC_API_KEY`) | none | Anthropic API key, read from the environment or a `.env` file |
| `MAX_UPLOAD_MB` | 100 | Upload size limit |
| `SESSION_TTL_SECONDS` | 3600 | Uploads are deleted after this long |
| `SESSION_ROOT` | system temp dir | Shared directory for sessions (must be shared by all workers) |
| `MODEL_MAIN`, `MODEL_RETRY` | `claude-sonnet-5-5`, `claude-opus-5-5` | Models for the main call and the single transform retry |
| `PIE_MAX_SLICES`, `BAR_MAX_CATEGORIES`, `MAX_POINTS`, `MAX_RECIPE_ROWS` | 8, 50, 50000, 200000 | Hard caps; anything over is grouped or sampled and reported |
| `SANDBOX_TIMEOUT_S`, `SANDBOX_MEMORY_MB`, `TRANSFORM_MAX_ROWS` | 30, 2048, 200000 | Transform sandbox limits |
| `USE_FALLBACKS` | 1 | Opt in to the server-side refusal fallback |
| `CHARTBOT_TRACE_DIR` | unset (tracing off) | Write one JSON line per pipeline stage to `<dir>/<date>.jsonl`, with model responses, code and the dataset profile (once per request, on the `profile` span); system prompts are stored once under `<dir>/prompts/<hash>.txt` and spans carry only the hash, and data frames appear as shapes, dtypes and at most 3 output rows. Local only and contains your data, so keep it out of git (`logs/` is ignored). Inspect with `python -m chartbot.trace_view [request id] [--full]` |

## Running locally

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
echo "API_KEY=your_key_here" > .env
python app.py
```

Production (the Dockerfile) runs `gunicorn` with four `gthread` workers. Sessions live on disk, so any worker can serve any request.

## Tests

```bash
pytest                      # unit and callback tests (model faked), about a minute
pytest -m slow -s           # includes a real 100 MB upload
CHARTBOT_EVAL=1 python -m tests.evals.run_eval   # live eval of about 40 adversarial prompts (calls the API)
```

## Privacy

Uploaded files are held temporarily on the server to produce your chart and are deleted automatically after one hour. A summary of your dataset (column names, types, ranges and a few sample rows) and your prompt are sent to Anthropic to generate the chart.

## Not in this version

Conversation or follow-ups, subplots, candlestick, waterfall and other `graph_objects` charts, forecasting, anomaly detection, clustering, database or API connectors, PDF reports, and static image export (HTML and spec JSON downloads are provided instead).

## Technology stack

Dash and Dash Mantine Components, Plotly, pandas, PyArrow, Pydantic, the Anthropic Python SDK (Claude Sonnet 5.5 and Claude Opus 5.5), Docker.
