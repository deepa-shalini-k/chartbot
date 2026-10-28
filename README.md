---
title: ChaRtBot
emoji: 📊
sdk: docker
app_file: app.py
pinned: true
license: mit
short_description: Generative Analytics
---

# ChaRtBot 📊

**Ask questions about your data. Get answers as charts.**

ChaRtBot turns one CSV and one prompt into one interactive Plotly chart. The model writes a small JSON *spec*; tested recipe code draws it. You can then edit the spec and redraw instantly, with no further AI call.

## What is ChaRtBot?

ChaRtBot is deliberately not a chat. You attach exactly one CSV (up to 100 MB) and write one request. The result is either a chart or a clear explanation of why no honest chart can be made, with up to three clickable suggestions that are checked against your data so they work.

### Key features

- **Fast common path**: one structured model call, no generated code and no fix-up loop. Aggregation that the spec can express (filter, group, top N, date parts, sort) runs in plain pandas.
- **Every chart is built by tested code**: all Plotly Express chart types, plus Sankey and dumbbell. Quality does not depend on the model remembering Plotly details.
- **Honest outcomes**: a chart, a chart with a list of adjustments (for example "80 categories shown as the top 15 plus Other"), or a decline with a reason.
- **Edit without waiting**: change chart type, columns, colours, title and labels with form controls, or edit the full spec as JSON. Edits are validated and redrawn with no model call.
- **Colour-vision-friendly by default**: every chart uses a palette that stays distinguishable under protan, deutan and tritan vision, from 2 to 20 categories. Colours you name always win. See [Colour and accessibility](#colour-and-accessibility).
- **Safe transforms**: when a request needs more than the declarative steps, the model writes a pandas function that runs in a sandboxed subprocess (timeout, memory limit, pandas and numpy only).
- **A calm, accessible interface**: an earthy palette defined once in `chartbot/ui_theme.py`, one font stack in the app and inside the charts, Enter to send, colour pickers with colour-blind-safe swatches. See [Design system](#design-system).

## Colour and accessibility

Every chart is drawn in a colour-vision-deficiency (CVD) friendly palette unless you ask for something else. All of it lives in `chartbot/theme.py`.

| Data | Default |
| --- | --- |
| One colour (no colour column) | the first palette colour, Okabe-Ito blue `#0072B2` |
| 2 categories | blue `#0072B2` and orange `#E69F00`: different hue and different lightness |
| 3 to 8 categories | Okabe-Ito, most distinguishable first; yellow and black are the last two picks |
| 9 to 10 categories | the Paul Tol "Safe" set |
| 11 to 20 categories | see below |
| Numeric, one sign | Viridis |
| Numeric with negative and positive values | a blue-orange diverging scale centred on 0 (never red-green) |

Nothing defaults to a rainbow, jet, hsv or red-green scale, including heatmaps, density plots and maps. A safety net in `apply_layout` also sets the figure's colour sequence and default colour scales, so a trace that was never coloured explicitly still draws in the palette.

**11 to 20 categories.** Hue alone cannot separate that many colours under CVD, so ChaRtBot never relies on colour alone, and never repeats a colour silently:

- Bars, pies, treemaps, sunbursts, boxes, histograms and other charts that can merge categories keep the 8 largest and group the rest into a neutral grey **Other**. A chart note says so.
- Scatter, line, area and similar charts keep every category, switch to a 20-colour palette that varies in lightness as well as hue, and add **marker symbols** (scatter), **line dashes** (line) or **fill patterns** (area). A chart note says so.
- Above 20 categories even that would repeat a colour, so those charts keep 19 plus Other.
- Sankey nodes are labelled directly, so they use the same palette and only repeat colours (with a note) above 20 nodes.

**Choosing your own colours.** Name them in the prompt ("bars in red and orange", "#2a9d8f", "using the Viridis scale") or type them in the **Colours** box of the edit panel (comma or semicolon separated). They win over every default, for every chart type, and are passed to Plotly as written: hex codes, `rgb()` and CSS colour names such as `red` or `hotpink` are not remapped. A spaced name such as "sky blue" is tidied to `skyblue`. A single entry that names a scale (`Blues`, `viridis`) colours a continuous chart. Fewer colours than categories: yours come first and the rest are filled from the default palette, skipping any that look like one you chose (with a note). More colours than categories: the first ones are used. A colour Plotly cannot draw is ignored, with a note. ChaRtBot does not second-guess your colours.

The model is told to put colours in the spec only when your words name them, so a request such as "make it colourful" keeps the CVD-friendly defaults.

## Design system

The interface is built with Dash Mantine Components. Every UI colour is defined once, in `chartbot/ui_theme.py`; the Mantine theme and the CSS custom properties (`--cb-*`) are generated from it at startup and injected into the page, and `assets/custom.css` and the scripts only ever say `var(--cb-...)`.

**Change a colour by editing one hex in `chartbot/ui_theme.py`.** Nothing else needs to change: the ten Mantine shades of that colour are regenerated (shade 6 is always the hex you wrote), and the CSS variables follow. `tests/test_ui_theme.py` checks the contrast of every text, icon and border pair, so a bad edit fails the test instead of shipping.

| Role | Name | Hex | Used for |
| --- | --- | --- | --- |
| Primary | Forest green | `#2F4A3A` (hover `#253B2E`, pressed `#1D2F24`) | main buttons, active tab, focus ring, links |
| Secondary | Walnut brown | `#6B4A33` | secondary buttons, heading accents, icons |
| Accent | Terracotta | `#B4583A` | sparingly: the upload "reading" shimmer, key badges |
| Soft fill | Sage | `#8FA58A` | selected rows, hover washes |
| Border | Sand | `#E2D8C5` | card borders |
| Divider | Hairline | `#ECE4D3` | dividers, chart gridlines |
| Page | Cream | `#F4EEE1` | page background |
| Card | Parchment | `#FBF8F2` | cards |
| Canvas | White | `#FFFFFF` | the chart itself |
| Text | Ink / Muted | `#262A24` / `#6A6558` | text / secondary text |
| Success, warning, error, info | Moss, Ochre, Brick, Slate-teal | `#4F7A4A`, `#B7791F` (text `#8A5A12`), `#A63D2F`, `#3E6B6B` | alerts and status |

A few tokens are derived from these in code rather than typed (a lighter sage for selected rows, the input outline colour, and text variants that are only darkened as far as needed to reach 4.5:1). UI colours are never chart data colours: the colour-blind-safe data palettes in `chartbot/theme.py` are separate and unchanged.

**Fonts.** One stack everywhere, including inside the charts: `-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Inter", "Helvetica Neue", Helvetica, Arial, sans-serif`. Apple's website uses SF Pro, which may only be used as a system font on Apple devices and cannot be bundled, so Apple devices get it natively and everything else gets the self-hosted [Inter](https://rsms.me/inter/) (SIL Open Font License, in `assets/fonts/`), the closest freely licensed match. No request goes to a font service. The JSON editor alone uses a monospace stack.

**Logo and icons.** The logo is `assets/brand/brain-circuit-square.svg` (white line art, so it always sits on the primary colour). To swap it, replace that file and run `python scripts/make_icons.py` (needs Pillow and an installed Chromium-based browser); it rewrites the favicon, Apple touch icon, 192 and 512 icons and the social-card image in `assets/`. The web manifest is served by the app from the tokens.

**Keyboard.** In the prompt box Enter sends, Shift+Enter inserts a new line, and Enter does nothing while a run is in progress or the box is empty.

## Pie charts

Pies are always donuts, drawn by a handwritten recipe (`chartbot/recipes/handwritten.py`, geometry in `pie_layout.py`) instead of Plotly's own labels:

- **Labels outside, with leader lines.** Every slice is labelled "Name, 9.6%" (slices under 0.1% read "<0.1%") on a line from the ring's edge, so even a 0.2% slice can be matched to its label. Labels sit in a left and a right column, spread out so neighbouring thin slices never overlap, and long names are shortened with an ellipsis (hover shows the full name, the value and the share). There is no legend and no text inside a slice. The chart needs about 1,000 px of width for the longest labels; narrower windows crop them.
- **The total in the hole.** The hole shows the sum of the slices drawn (including a grouped Other) as a big number, with a caption: the values column's label, or "rows" when the chart counts rows. Large and small totals are shortened (3.4B, 0.0034) and the text scales with the hole. Rows a pie cannot draw (missing, zero or negative values) are left out, and a chart note says so.
- **When the hole is empty.** A total is only shown when adding the slices makes sense. A column made by a mean, median, min, max or distinct-count step, or named like a rate, ratio, share or average, leaves the hole empty, and so does a column from a model-written transform unless its name says it is a count or a sum.
- Slices run largest first, clockwise from 12 o'clock, with the grey Other last. Colours work as everywhere else.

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
assets/custom.css       Layout and finish; only var(--cb-...) colours
assets/upload.js        Browser-side streaming upload with a real progress bar
assets/prompt.js        Enter sends, Shift+Enter inserts a new line
assets/fonts, brand     Self-hosted Inter, the logo and generated icons
chartbot/
  config.py             Every tunable: upload limit, caps, models, timeouts (env-overridable)
  upload.py, session.py Streaming Flask upload route, CSV sniffing and tidy-up, Parquet, per-session store (1 hour TTL)
  profiler.py           Full-dataset profile as JSON
  schema.py             Chart spec, prep steps, response envelope, and the compact wire format the model returns
  prompts.py, llm.py    Cached system prompt, structured calls, friendly API errors
  prep.py               Declarative data steps
  sandbox.py, sandbox_runner.py   Sandboxed model-written transforms
  validate.py           Spec vs dataframe checks (same code for model specs and user edits)
  ui_theme.py, ui_shell.py   UI design tokens (the only place a UI colour is written), page head, icons, manifest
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

Conversation or follow-ups, subplots, candlestick, waterfall and other `graph_objects` charts, forecasting, anomaly detection, clustering, database or API connectors, PDF reports, and exporting charts from the app (the chart toolbar's camera icon still saves a PNG).

## Technology stack

Dash and Dash Mantine Components, Plotly, pandas, PyArrow, Pydantic, the Anthropic Python SDK (Claude Sonnet 5.5 and Claude Opus 5.5), Docker.
