import json
import logging

import dash
import dash_mantine_components as dmc
from dotenv import load_dotenv
import plotly.graph_objects as go
from dash import ALL, ClientsideFunction, Input, Output, State, callback, ctx, dcc, html, no_update

from chartbot import editor, jobs, pipeline, session, tracing, upload
from chartbot.config import config
from gallery_data import GALLERY_DATA
from utils import helpers

load_dotenv()  # so CHARTBOT_TRACE_DIR from .env is set before the first request, not only at the first model call

app = dash.Dash(__name__, suppress_callback_exceptions=True)
server = app.server
server.register_blueprint(upload.bp)

logger = logging.getLogger(__name__)

SPINNER_HIDDEN = {"display": "none"}
HIDDEN = {"display": "none"}
SHOWN = {"display": "block"}
EXPLORER_ROWS = 500
POLL_MS = 400

LINK_STYLE = {"color": "#6941C6", "textDecoration": "none"}
SECTION_TITLE = {"fontSize": "12px", "fontWeight": "600", "color": "#667085", "marginBottom": "8px", "letterSpacing": "0.02em"}
SMALL_TEXT = {"fontSize": "11px", "color": "#69707D", "lineHeight": "1.6"}


def _how_it_works():
    steps = [
        ("Upload your data:", " Choose one CSV file (up to %d MB). ChaRtBot reads the whole file and summarises every column, so nothing is guessed from a sample." % config.MAX_UPLOAD_MB),
        ("Describe one chart:", " Write a single request that names the columns and how they should be used (grouping, aggregation, filtering). The prompt unlocks once a file is attached."),
        ("Review the chart:", " ChaRtBot draws the chart and lists any adjustments it made, for example grouping many categories into Other."),
        ("Edit without waiting:", " Open Edit chart to change the chart type, columns, colours, title or labels, or edit the spec directly. Edits redraw instantly with no AI call."),
        ("Share or export:", " Download the interactive chart as HTML, or the spec as JSON to keep the exact settings."),
    ]
    return html.Div([
        html.Ol(
            [html.Li([html.Strong(title), text], style={"marginBottom": "16px"}) for title, text in steps],
            style={"fontSize": "13px", "lineHeight": "1.6", "color": "#344054", "paddingLeft": "20px"},
        ),
        html.H4("Tips for better results:", style={"fontSize": "13px", "fontWeight": "600", "color": "#344054", "marginTop": "24px", "marginBottom": "12px"}),
        html.Ul([
            html.Li("Mention specific column names from your dataset"),
            html.Li("Ask for one chart at a time"),
            html.Li("Say which colours you want, or leave it to the colour-blind-friendly defaults"),
            html.Li("Include any grouping, aggregation or filtering you need"),
        ], style={"fontSize": "12px", "lineHeight": "1.6", "color": "#475467", "paddingLeft": "20px"}),
    ])


def _editor_panel():
    return html.Div(
        dmc.Accordion(
            children=[dmc.AccordionItem([
                dmc.AccordionControl(html.Span("Edit chart", style={"fontWeight": "600", "fontSize": "15px"})),
                dmc.AccordionPanel(dmc.Tabs(
                    value="form",
                    children=[
                        dmc.TabsList([dmc.TabsTab("Form", value="form"), dmc.TabsTab("JSON (advanced)", value="json")]),
                        dmc.TabsPanel(value="form", pt="md", children=[
                            dmc.SimpleGrid(cols={"base": 1, "sm": 2}, spacing="sm", children=[
                                dmc.Select(id="editor-chart-type", label="Chart type", data=editor.chart_type_options(), searchable=True, allowDeselect=False),
                                dmc.TextInput(id="editor-title", label="Title"),
                                dmc.TextInput(id="editor-label-x", label="X axis label"),
                                dmc.TextInput(id="editor-label-y", label="Y axis label"),
                                dmc.TextInput(id="editor-colours", label="Colours (optional)", placeholder="e.g. #0072B2, orange. Leave empty for colour-blind-friendly defaults.", style={"gridColumn": "1 / -1"}),
                            ]),
                            html.Div(id="role-pickers", style={"marginTop": "12px"}),
                            dmc.Button("Apply", id="apply-form", mt="md", color="blue"),
                        ]),
                        dmc.TabsPanel(value="json", pt="md", children=[
                            dmc.Textarea(id="spec-json", autosize=True, minRows=10, maxRows=24, styles={"input": {"fontFamily": "Consolas, Menlo, monospace", "fontSize": "12px"}}),
                            dmc.Button("Apply JSON", id="apply-json", mt="md", color="blue"),
                        ]),
                    ],
                )),
            ], value="editor")],
            chevronPosition="right", variant="filled",
            style={"border": "2px solid #E4E7EC", "borderRadius": "8px", "boxShadow": "0 1px 3px rgba(0, 0, 0, 0.1)"},
        ),
        id="editor-section", style=HIDDEN,
    )


def _results_section():
    return html.Div([
        html.Div(id="result-message"),
        html.Div(id="result-suggestions", style={"marginTop": "12px"}),
        html.Div(id="result-headline"),
        html.Div(id="result-adjustments", style={"marginTop": "8px"}),
        dcc.Graph(id="chart-graph", figure={}, style=HIDDEN, config={"displaylogo": False}),
        html.Div(id="result-summary", style={"fontSize": "12px", "color": "#667085", "marginTop": "4px"}),
        html.Div([
            html.Button("Download chart (HTML)", id="download-html-button", className="pickBtn", type="button", style={"height": "36px", "padding": "0 16px", "fontFamily": "inherit"}),
            html.Button("Download spec (JSON)", id="download-spec-button", className="pickBtn", type="button", style={"height": "36px", "padding": "0 16px", "fontFamily": "inherit"}),
            dcc.Download(id="download-html"),
            dcc.Download(id="download-spec"),
        ], id="chart-actions", style={**HIDDEN, "gap": "10px", "marginTop": "8px", "justifyContent": "flex-end"}),
        html.Div(id="edit-error", style={"marginTop": "8px"}),
        html.Div(_editor_panel(), style={"marginTop": "12px"}),
    ], id="result-section", style=HIDDEN)


def _footer():
    return html.Div([
        html.Div([
            html.H3("Notes and Disclaimers", style=SECTION_TITLE),
            html.Ul([
                html.Li("AI-generated outputs may contain errors. Users should review their data, prompts, and the chart settings to verify that visualisations accurately reflect their intended analysis. Human oversight is required before use in decision-making."),
                html.Li("Uploaded files are held temporarily on the ChaRtBot server to produce your chart and are deleted automatically after one hour. A summary of your dataset (column names, types, value ranges and a few sample rows) and your prompt are sent to Anthropic to generate the chart. ChaRtBot does not otherwise log or retain your datasets, prompts or charts."),
            ], style={**SMALL_TEXT, "margin": "0", "paddingLeft": "16px"}),
        ], style={"marginBottom": "20px"}),
        html.Div([
            html.H3("About this project", style=SECTION_TITLE),
            html.P("ChaRtBot is a personal project created by Deepa Shalini K to explore AI-assisted data visualisation and user-centred analytical workflows.", style={**SMALL_TEXT, "margin": "0 0 8px 0"}),
            html.P([
                html.Strong("Contact: ", style={"fontWeight": "600"}),
                html.A("Email", href="mailto:shalini.jul97@gmail.com", target="_blank", style=LINK_STYLE),
                " · ",
                html.A("LinkedIn", href="https://www.linkedin.com/in/deepa-shalini-273385193/", target="_blank", style=LINK_STYLE),
            ], style={"fontSize": "11px", "color": "#98A2B3", "lineHeight": "1.6", "margin": "0"}),
        ]),
        html.P("© 2026 Deepa Shalini K. All rights reserved.", style={
            "fontSize": "10px", "color": "#434447", "textAlign": "center", "marginTop": "24px", "marginBottom": "0",
            "paddingTop": "20px", "borderTop": "1px solid #F2F4F7"}),
    ], style={"marginTop": "5px", "padding": "10px 0 16px 0"})


def _gallery_page():
    return html.Div([
        html.Section(
            html.Div([
                html.H2("Gallery", style={"margin": "0", "fontSize": "18px", "letterSpacing": "-0.02em"}),
                html.P("Browse charts generated by ChaRtBot — each card includes the prompt and the original dataset.",
                       style={"margin": "6px 0 0", "fontSize": "13px", "color": "var(--muted)"}),
            ], className="page-title"),
            className="page-head",
        ),
        html.Section([
            html.Article([
                html.Div([html.Img(src=item["image"], alt=f"Chart thumbnail {i + 1}")], className="thumb"),
                html.Div([
                    html.P(item["prompt"], className="gallery-prompt"),
                    html.Div(html.Div([
                        html.A("CSV", className="link", href=item["csv_link"], target="_blank" if item["csv_link"] != "#" else ""),
                        html.Span(item["badge"], className="badge") if item.get("badge") else None,
                    ], className="links"), className="meta"),
                ], className="content"),
            ], className="gallery-card")
            for i, item in enumerate(GALLERY_DATA)
        ], className="gallery-grid", **{"aria-label": "Gallery grid"}),
        html.Div(
            html.P("© 2026 Deepa Shalini K. All rights reserved.", style={
                "fontSize": "10px", "color": "#434447", "textAlign": "center", "marginTop": "20px", "marginBottom": "0",
                "paddingTop": "10px", "borderTop": "1px solid #F2F4F7"}),
            style={"marginTop": "10px", "padding": "0 0 16px 0"},
        ),
    ], id="gallery-page", style=HIDDEN)


def _header():
    tab_style = {"height": "30px", "padding": "0 16px"}
    return html.Header([
        html.Div([
            html.Div(className="mark", **{"aria-hidden": "true"}),
            html.Div([html.H1("ChaRtBot"), html.Div("Upload your data, describe the chart, and voila!", className="sub")]),
        ], className="brand"),
        html.Div([
            html.Button("New Chart", id="new-chart-button", className="pill", n_clicks=0,
                        style={"cursor": "pointer", "border": "none", "fontFamily": "inherit"}),
            html.Div([
                html.Button("CREATE", id="tab-create", className="tab active", type="button", style=tab_style,
                            **{"role": "tab", "aria-selected": "true"}),
                html.Button("GALLERY", id="tab-gallery", className="tab", type="button", style=tab_style,
                            **{"role": "tab", "aria-selected": "false"}),
            ], className="tabs", role="tablist", **{"aria-label": "ChaRtBot pages"}),
        ], style={"display": "flex", "alignItems": "center", "gap": "12px"}),
    ])


app.layout = dmc.MantineProvider(html.Div([
    html.Div([
        html.Div(className="ribbon a", **{"aria-hidden": "true"}),
        html.Div(className="ribbon b", **{"aria-hidden": "true"}),
        html.Main([
            _header(),
            html.Div([
                html.Div(dcc.Textarea(
                    id="prompt-textarea", disabled=True,
                    placeholder='Attach a CSV first. Then try: "Create a heatmap of weekly sales by month, highlighting high-volume days"',
                    style={"width": "100%", "height": "120px", "resize": "none", "border": "none", "outline": "none",
                           "background": "transparent", "color": "var(--ink)", "fontSize": "15px", "lineHeight": "1.55"},
                ), className="prompt"),
                html.Div([
                    html.Span("How it works ", style={"fontSize": "13px", "color": "#667085", "fontWeight": "500"}),
                    html.Span("ⓘ", id="info-icon", style={"cursor": "pointer", "fontSize": "14px", "color": "#6941C6", "marginLeft": "2px"}),
                ], style={"marginTop": "8px", "marginBottom": "16px"}),
                dmc.Drawer(title="How it works", id="info-drawer", padding="md", size="400px", position="right", children=[_how_it_works()]),
                html.Div([
                    html.Div([
                        html.Div([
                            dmc.Tooltip(
                                label=f"One CSV file, up to {config.MAX_UPLOAD_MB} MB", position="right", withArrow=True,
                                children=[html.Button(
                                    [html.Span("Choose file", id="upload-label")],
                                    id="upload-button", className="pickBtn", type="button",
                                    style={"height": "40px", "padding": "0 20px", "minWidth": "120px", "fontFamily": "inherit"},
                                )],
                            ),
                            html.Div(id="file-name-display", style={"fontSize": "12px", "color": "#067A55", "fontWeight": "600"}),
                        ], style={"display": "flex", "alignItems": "center", "gap": "12px"}),
                        html.Div(id="upload-progress", children=html.Div(id="upload-progress-bar"), style=HIDDEN),
                        html.Div(id="upload-status", style=HIDDEN),
                        html.Div(id="upload-config", style=HIDDEN, **{"data-max-mb": str(config.MAX_UPLOAD_MB)}),
                    ]),
                    html.Button(
                        [dmc.Loader(id="viz-spinner", type="oval", size=14, color="#FFFFFF", style=SPINNER_HIDDEN), html.Span("Visualise", id="viz-label")],
                        id="submit-button", className="submitBtn", type="button", n_clicks=0, disabled=True,
                        style={"height": "40px", "padding": "0 20px", "minWidth": "120px", "fontFamily": "inherit"},
                        **{"aria-live": "polite"},
                    ),
                ], className="row"),
                html.Div(id="run-status", style=HIDDEN),
                html.Div(id="dataset-explorer", style={"marginTop": "10px"}),
                html.Div(_results_section(), style={"marginTop": "10px"}),
                _footer(),
                dcc.Store(id="session-store"),
                dcc.Store(id="run-store"),
                dcc.Store(id="spec-store"),
                dcc.Store(id="columns-store"),
                dcc.Store(id="suggestions-store"),
                dcc.Store(id="usage-store"),
                dcc.Interval(id="poll", interval=POLL_MS, disabled=True, n_intervals=0),
            ], id="visualizer-page", style={"marginTop": "10px"}),
            _gallery_page(),
        ], className="card", role="main"),
    ], className="shell"),
], className="viewport"))


# ---------------------------------------------------------------------------------------------------------------------
# Small view helpers
# ---------------------------------------------------------------------------------------------------------------------

def _status_view(label: str):
    return (
        [dmc.Loader(type="oval", size=14, color="#2563EB"), html.Span(label, style={"fontSize": "13px", "color": "#344054", "fontWeight": "600"})],
        {"display": "flex", "alignItems": "center", "gap": "10px", "marginTop": "14px"},
    )


def _message_view(text: str, severity: str = "info"):
    return (html.Span(text, style={"fontSize": "13px", "color": "#B42318" if severity == "error" else "#344054"}), {"display": "block", "marginTop": "14px"})


# Order matters: _result_outputs() and _result_values() must stay in step.
RESULT_OUTPUT_IDS = [
    ("result-section", "style"), ("result-message", "children"), ("result-suggestions", "children"),
    ("result-headline", "children"), ("result-adjustments", "children"), ("chart-graph", "figure"),
    ("chart-graph", "style"), ("chart-actions", "style"), ("editor-section", "style"), ("spec-store", "data"),
    ("columns-store", "data"), ("suggestions-store", "data"), ("spec-json", "value"), ("editor-chart-type", "value"),
    ("editor-title", "value"), ("editor-colours", "value"), ("editor-label-x", "value"), ("editor-label-y", "value"),
    ("edit-error", "children"),
]


def _result_outputs(duplicate: bool = True):
    return [Output(i, p, allow_duplicate=duplicate) for i, p in RESULT_OUTPUT_IDS]


def _alert(children, title, color):
    return dmc.Alert(children, title=title, color=color, variant="light")


def _result_values(result: dict):
    """Turn a serialised pipeline result into values for RESULT_OUTPUT_IDS."""
    outcome = result.get("outcome")
    message = suggestions_view = headline = adjustments = None
    suggestions = result.get("suggestions") or []

    if outcome in ("plot", "plot_adjusted") and result.get("figure"):
        if result.get("headline"):
            headline = dmc.Text(result["headline"], size="xl", fw=700, mb="xs")
        if result.get("adjustments"):
            adjustments = _alert(html.Ul([html.Li(a) for a in result["adjustments"]], style={"margin": "0", "paddingLeft": "18px"}), "Adjusted for you", "blue")
        spec = result["spec"]
        labels = spec.get("labels") or {}
        return (
            SHOWN, None, None, headline, adjustments, json.loads(result["figure"]), {"width": "100%", "marginTop": "8px"},
            {"display": "flex", "gap": "10px", "marginTop": "8px", "justifyContent": "flex-end"}, SHOWN, spec,
            result.get("columns") or [], [], editor.spec_json(spec), spec["chart_type"], spec["title"],
            editor.colours_text(spec.get("colors")), labels.get("x", ""), labels.get("y", ""), None,
        )

    if outcome == "decline":
        message = _alert(result.get("message") or "That request could not be charted.", "I can't chart that", "yellow")
        if suggestions:
            suggestions_view = html.Div([
                html.Div("Try one of these instead:", style={"fontSize": "12px", "color": "#667085", "marginBottom": "6px"}),
                html.Div([
                    html.Button(s["label"], id={"type": "suggestion", "index": i}, className="pickBtn", type="button", n_clicks=0,
                                style={"height": "36px", "padding": "0 16px", "fontFamily": "inherit"})
                    for i, s in enumerate(suggestions)
                ], style={"display": "flex", "gap": "10px", "flexWrap": "wrap"}),
            ])
    else:
        message = _alert(html.Div([
            html.Div(result.get("message") or "Something went wrong while building your chart."),
            html.Div("Press Visualise to try again.", style={"marginTop": "6px", "fontSize": "12px", "color": "#667085"}),
        ]), "Something went wrong", "red")
    return (
        SHOWN, message, suggestions_view, None, None, {}, HIDDEN, HIDDEN, HIDDEN, None, [], suggestions,
        no_update, no_update, no_update, no_update, no_update, no_update, None,
    )


# ---------------------------------------------------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------------------------------------------------

@callback(Output("info-drawer", "opened"), Input("info-icon", "n_clicks"), State("info-drawer", "opened"), prevent_initial_call=True)
def toggle_drawer(n_clicks, opened):
    return not opened


# After upload: unlock the prompt, show the file name. The prompt stays disabled until a CSV is attached.
app.clientside_callback(
    """
    function(data) {
        if (!data || !data.session_id) {
            return [true, "Choose file", ""];
        }
        return [false, "Replace file", "\\u2713 " + data.filename + " (" + Number(data.rows).toLocaleString() + " rows, " + data.columns + " columns)"];
    }
    """,
    Output("prompt-textarea", "disabled"),
    Output("upload-label", "children"),
    Output("file-name-display", "children"),
    Input("session-store", "data"),
)

# The Visualise button needs a file, a prompt, and no run in flight (the poll interval is only enabled while running)
app.clientside_callback(
    """
    function(prompt, data, pollDisabled) {
        const ready = !!(prompt && prompt.trim() && data && data.session_id);
        return !(ready && pollDisabled);
    }
    """,
    Output("submit-button", "disabled"),
    Input("prompt-textarea", "value"),
    Input("session-store", "data"),
    Input("poll", "disabled"),
)


# "Done in 9.4 s · ..." under the chart; assets/summary.js measures the time from the click to the chart being drawn
app.clientside_callback(
    ClientsideFunction("chartbot", "summary"),
    Output("result-summary", "children"),
    Input("usage-store", "data"),
    prevent_initial_call=True,
)


@callback(Output("dataset-explorer", "children"), Input("session-store", "data"))
def show_dataset(data):
    """Preview the first rows from the saved Parquet, never the whole dataset."""
    if not data or not data.get("session_id") or not session.exists(data["session_id"]):
        return None
    try:
        df = session.load_dataframe(data["session_id"])
    except (OSError, ValueError):
        return None
    return html.Div(dmc.Accordion(
        children=[dmc.AccordionItem([
            dmc.AccordionControl(html.Div([
                html.Span("Explore Dataset", style={"fontWeight": "600", "fontSize": "15px"}),
                html.Span(f" ({len(df):,} rows, {len(df.columns)} columns; first {min(len(df), EXPLORER_ROWS)} shown)",
                          style={"fontSize": "13px", "color": "#667085", "marginLeft": "8px"}),
            ])),
            dmc.AccordionPanel(helpers.create_ag_grid(df.head(EXPLORER_ROWS).astype({c: "string" for c in df.select_dtypes("datetime").columns}))),
        ], value="dataset")],
        chevronPosition="right", variant="filled",
        style={"border": "2px solid #E4E7EC", "borderRadius": "8px", "boxShadow": "0 1px 3px rgba(0, 0, 0, 0.1)"},
    ), style={"marginTop": "20px"})


@callback(
    Output("run-store", "data"),
    Output("poll", "disabled"),
    Output("run-status", "children"),
    Output("run-status", "style"),
    Output("result-section", "style", allow_duplicate=True),
    Output("prompt-textarea", "value", allow_duplicate=True),
    Input("submit-button", "n_clicks"),
    Input({"type": "suggestion", "index": ALL}, "n_clicks"),
    State("prompt-textarea", "value"),
    State("session-store", "data"),
    State("suggestions-store", "data"),
    State("run-store", "data"),
    prevent_initial_call=True,
)
def start_run(_submit, suggestion_clicks, prompt_text, session_data, suggestions, run_data):
    """Begin a run in the background and return at once, so the page can show real progress."""
    trigger = ctx.triggered_id
    if isinstance(trigger, dict):
        if not any(suggestion_clicks or []) or not suggestions or trigger["index"] >= len(suggestions):
            return (no_update,) * 6
        prompt = suggestions[trigger["index"]]["prompt"]
    elif trigger == "submit-button":
        prompt = prompt_text
    else:
        return (no_update,) * 6
    prompt = (prompt or "").strip()
    if not prompt or not session_data or not session.exists(session_data.get("session_id")):
        children, style = _message_view("Your upload has expired or is missing. Please upload the file again.", "error") if prompt else _message_view("Please enter a prompt.", "error")
        return no_update, True, children, style, no_update, no_update
    # The request id travels in session-store; jobs.start hands it (and this span) on to the worker thread
    with tracing.bind(tracing.request_id_of(session_data)):
        if isinstance(trigger, dict):
            with tracing.traced("suggestion_click", index=trigger["index"], prompt=prompt, label=suggestions[trigger["index"]].get("label")):
                run_id = jobs.start(session_data["session_id"], prompt)
        else:
            run_id = jobs.start(session_data["session_id"], prompt)
    children, style = _status_view(pipeline.STATE_LABELS[pipeline.UNDERSTANDING])
    return {"run_id": run_id, "prompt": prompt}, False, children, style, HIDDEN, prompt


@callback(
    Output("run-status", "children", allow_duplicate=True),
    Output("run-status", "style", allow_duplicate=True),
    Output("poll", "disabled", allow_duplicate=True),
    Output("usage-store", "data"),
    *_result_outputs(),
    Input("poll", "n_intervals"),
    State("run-store", "data"),
    State("session-store", "data"),
    prevent_initial_call=True,
)
def poll_run(_, run_data, session_data):
    """Show the stage the pipeline is in; when it finishes, show the result."""
    unchanged = (no_update,) * len(RESULT_OUTPUT_IDS)
    if not run_data or not session_data:
        return no_update, no_update, True, no_update, *unchanged
    status = jobs.poll(session_data["session_id"], run_data["run_id"])
    if status["status"] == "running":
        children, style = _status_view(status.get("label", "Working"))
        return children, style, False, no_update, *unchanged
    if status["status"] == "missing":
        children, style = _message_view("Your upload has expired. Please upload the file again.", "error")
        return children, style, True, no_update, *unchanged
    usage = status.get("usage")
    shown = status["result"].get("outcome") in ("plot", "plot_adjusted") and status["result"].get("figure")
    return None, HIDDEN, True, {"run_id": run_data["run_id"], **usage} if usage and shown else None, *_result_values(status["result"])


def _apply(spec_payload: dict, session_data):
    """Re-validate and redraw an edited spec with no model call."""
    if not session_data or not session.exists(session_data.get("session_id")):
        return _edit_failed("Your upload has expired. Please upload the file again.")
    with tracing.bind(tracing.request_id_of(session_data)):
        result = pipeline.rerender(session_data["session_id"], spec_payload)
    if result.outcome == "error":
        return _edit_failed(result.message)
    values = list(_result_values(jobs.serialise(result)))
    values[RESULT_OUTPUT_IDS.index(("result-message", "children"))] = None
    values[RESULT_OUTPUT_IDS.index(("result-suggestions", "children"))] = None
    values[RESULT_OUTPUT_IDS.index(("suggestions-store", "data"))] = []
    return tuple(values)


def _edit_failed(message: str):
    values = [no_update] * len(RESULT_OUTPUT_IDS)
    values[RESULT_OUTPUT_IDS.index(("edit-error", "children"))] = _alert(message, "That change could not be applied", "red")
    return tuple(values)


@callback(
    *_result_outputs(),
    Input("apply-form", "n_clicks"),
    State("editor-chart-type", "value"),
    State("editor-title", "value"),
    State("editor-colours", "value"),
    State("editor-label-x", "value"),
    State("editor-label-y", "value"),
    State({"type": "role", "role": ALL}, "value"),
    State({"type": "role", "role": ALL}, "id"),
    State("spec-store", "data"),
    State("session-store", "data"),
    prevent_initial_call=True,
)
def apply_form(_, chart_type, title, colours, label_x, label_y, role_values, role_ids, spec, session_data):
    if not spec:
        return _edit_failed("There is no chart to edit yet.")
    by_role = {i["role"]: v for i, v in zip(role_ids, role_values)}
    return _apply(editor.apply_form(spec, chart_type, title, colours, label_x, label_y, by_role), session_data)


@callback(
    *_result_outputs(),
    Input("apply-json", "n_clicks"),
    State("spec-json", "value"),
    State("session-store", "data"),
    prevent_initial_call=True,
)
def apply_json(_, text, session_data):
    try:
        payload = editor.parse_json_spec(text or "")
    except ValueError as error:
        return _edit_failed(str(error))
    return _apply(payload, session_data)


@callback(
    Output("role-pickers", "children"),
    Input("editor-chart-type", "value"),
    Input("columns-store", "data"),
    State("spec-store", "data"),
)
def build_role_pickers(chart_type, columns, spec):
    """Column pickers for the chosen chart type, listing the columns of the post-prep data."""
    if not chart_type or not columns:
        return None
    args = (spec or {}).get("args", {})
    names = [c["name"] for c in columns]
    pickers = []
    for role, kind in editor.roles_for(chart_type):
        common = dict(id={"type": "role", "role": role}, label=editor.ROLE_TITLES.get(role, role), data=names, searchable=True)
        if kind == editor.COLUMNS:
            value = args.get(role) or []
            pickers.append(dmc.MultiSelect(value=[v for v in value if v in names], **common))
        else:
            value = args.get(role)
            pickers.append(dmc.Select(value=value if value in names else None, clearable=True, **common))
    if not pickers:
        return html.Div("This chart type uses every numeric column, so there are no columns to pick.", style={"fontSize": "12px", "color": "#667085"})
    return dmc.SimpleGrid(cols={"base": 1, "sm": 3}, spacing="sm", children=pickers)


@callback(Output("download-html", "data"), Input("download-html-button", "n_clicks"), State("chart-graph", "figure"), prevent_initial_call=True)
def download_html(_, figure):
    if not figure or not figure.get("data"):
        return no_update
    return dcc.send_string(go.Figure(figure).to_html(), "chart.html")


@callback(Output("download-spec", "data"), Input("download-spec-button", "n_clicks"), State("spec-store", "data"), prevent_initial_call=True)
def download_spec(_, spec):
    if not spec:
        return no_update
    return dcc.send_string(editor.spec_json(spec), "chart-spec.json")


@callback(
    Output("session-store", "data", allow_duplicate=True),
    Output("run-store", "data", allow_duplicate=True),
    Output("poll", "disabled", allow_duplicate=True),
    Output("prompt-textarea", "value", allow_duplicate=True),
    Output("run-status", "style", allow_duplicate=True),
    Output("result-section", "style", allow_duplicate=True),
    Output("upload-status", "style", allow_duplicate=True),
    Input("new-chart-button", "n_clicks"),
    State("session-store", "data"),
    prevent_initial_call=True,
)
def reset(n_clicks, session_data):
    """Start over: drop the uploaded data now rather than waiting for the hourly clean-up."""
    if session_data and session.exists(session_data.get("session_id")):
        session.delete_session(session_data["session_id"])
    return None, None, True, "", HIDDEN, HIDDEN, HIDDEN


@callback(
    Output("tab-create", "className"),
    Output("tab-gallery", "className"),
    Output("visualizer-page", "style"),
    Output("gallery-page", "style"),
    Output("new-chart-button", "style"),
    Input("tab-create", "n_clicks"),
    Input("tab-gallery", "n_clicks"),
    prevent_initial_call=True,
)
def switch_tabs(visualizer_clicks, gallery_clicks):
    """Handle tab switching between Visualizer and Gallery."""
    pill = {"cursor": "pointer", "border": "none", "fontFamily": "inherit"}
    if ctx.triggered_id == "tab-gallery":
        return "tab", "tab active", HIDDEN, {"marginTop": "10px"}, HIDDEN
    return "tab active", "tab", {"marginTop": "10px"}, HIDDEN, pill


if __name__ == "__main__":
    app.run(debug=True)
