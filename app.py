import json
import logging

import dash
import dash_mantine_components as dmc
from dash_iconify import DashIconify
from dotenv import load_dotenv
from dash import ALL, ClientsideFunction, Input, Output, State, callback, ctx, dcc, html, no_update

from chartbot import editor, jobs, pipeline, session, theme, tracing, ui_shell, ui_theme, upload
from chartbot.config import config
from gallery_data import GALLERY_DATA
from utils import helpers

load_dotenv()  # so CHARTBOT_TRACE_DIR from .env is set before the first request, not only at the first model call

app = dash.Dash(__name__, suppress_callback_exceptions=True, title=ui_shell.APP_NAME, update_title=ui_shell.UPDATE_TITLE)
app.index_string = ui_shell.index_string()
server = app.server
server.register_blueprint(upload.bp)
ui_shell.register(server)

logger = logging.getLogger(__name__)

HIDDEN = {"display": "none"}
SHOWN = {"display": "block"}
EXPLORER_ROWS = 500
POLL_MS = 400
MAX_CHART_COLOURS = 20

PROMPT_PLACEHOLDER = 'Attach a CSV first. Then try: "Create a heatmap of weekly sales by month, highlighting high-volume days"'
COLOUR_HELP = ("Leave empty to use the colour-blind-friendly defaults. The swatches are the colour-blind-safe Okabe-Ito set; "
               "you can also use the picker or type a hex code or a name such as orange.")
COLOUR_ERROR = f"That is not a colour Plotly can draw. Use a hex code such as {theme.OKABE_ITO[0]} or a CSS name such as orange."


def _icon(name: str, size: int = 18):
    return DashIconify(icon=f"tabler:{name}", width=size, height=size)


def _logo(size: int, class_name: str = "cb-avatar", **props):
    """The ChaRtBot logo in a round avatar. The logo is white line art, so the avatar's background (the primary colour) carries it."""
    return dmc.Avatar(src=ui_shell.LOGO_SRC, alt=ui_shell.LOGO_ALT, radius="xl", size=size, className=class_name, **props)


def _copyright():
    return dmc.Text("© 2026 Deepa Shalini K. All rights reserved.", className="cb-caption", ta="center")


# ---------------------------------------------------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------------------------------------------------

def _how_it_works():
    steps = [
        ("cloud-upload", "Upload your data", f"Choose one CSV file (up to {config.MAX_UPLOAD_MB} MB). ChaRtBot reads the whole file and summarises every column, so nothing is guessed from a sample."),
        ("message-circle", "Describe one chart", "Write a single request that names the columns and how they should be used (grouping, aggregation, filtering). The prompt unlocks once a file is attached."),
        ("chart-bar", "Review the chart", "ChaRtBot draws the chart and lists any adjustments it made, for example grouping many categories into Other."),
        ("adjustments-horizontal", "Edit without waiting", "Use Edit chart to change the chart type, columns, colours, title or labels, or edit the spec directly. Edits redraw instantly with no AI call."),
    ]
    tips = [
        "Mention specific column names from your dataset",
        "Ask for one chart at a time",
        "Say which colours you want, or leave it to the colour-blind-friendly defaults",
        "Include any grouping, aggregation or filtering you need",
    ]
    return dmc.Stack(gap="lg", children=[
        dmc.Stack(gap="md", children=[
            dmc.Group(gap="sm", align="flex-start", wrap="nowrap", children=[
                dmc.ThemeIcon(_icon(icon, 18), variant="light", color="forest", size="lg", radius="md"),
                dmc.Stack(gap=2, children=[dmc.Text(title, fw=600, size="sm"), dmc.Text(text, size="sm", c="dimmed")]),
            ])
            for icon, title, text in steps
        ]),
        dmc.Stack(gap="xs", children=[
            dmc.Title("Tips for better results", order=4),
            html.Ul([html.Li(t) for t in tips], className="cb-tips"),
        ]),
    ])


def _colour_row(index: int, value: str = ""):
    return dmc.Group(className="cb-colour-row", gap="xs", wrap="nowrap", children=[
        dmc.ColorInput(
            id={"type": "colour", "index": index}, value=value, label=f"Colour {index + 1}", classNames={"label": "cb-sr-only"},
            format="hex", withPicker=True, swatches=theme.OKABE_ITO, swatchesPerRow=8, fixOnBlur=False,
            placeholder=f"{theme.OKABE_ITO[0]} or a name such as orange", style={"flex": 1},
        ),
        dmc.ActionIcon(_icon("x", 16), id={"type": "colour-remove", "index": index}, variant="subtle", color="brick", size="lg",
                       n_clicks=0, **{"aria-label": f"Remove colour {index + 1}"}),
    ])


def _colour_editor():
    return dmc.Stack(gap="xs", children=[
        dmc.SegmentedControl(
            id="colour-mode", value=editor.COLOUR_MODE, size="xs", fullWidth=True, color="forest",
            data=[{"value": editor.COLOUR_MODE, "label": "Colours"}, {"value": editor.SCALE_MODE, "label": "Colour scale"}],
        ),
        html.Div(id="colour-colours-panel", children=dmc.Stack(gap="xs", children=[
            dmc.Stack(id="colour-rows", gap="xs"),
            dmc.Button("Add colour", id="colour-add", className="cb-colour-add", variant="subtle", color="forest", size="compact-sm",
                       leftSection=_icon("plus", 14), n_clicks=0),
            dmc.Text(COLOUR_HELP, className="cb-caption"),
        ])),
        html.Div(id="colour-scale-panel", style=HIDDEN, children=dmc.Select(
            id="colour-scale", label="Colour scale", data=editor.scale_options(), searchable=True, clearable=True,
            placeholder="e.g. Blues or Viridis", description="Used by charts that colour by a number. Leave empty for the default scale.",
        )),
        dcc.Store(id="editor-colours"),  # the colours the drawn chart has, as text; the pickers are rebuilt from it
    ])


def _editor_panel():
    footer = dmc.Group(className="cb-editor-footer", gap="xs", mt="md", children=[
        dmc.Button("Apply", id="apply-form", leftSection=_icon("check", 16)),
        dmc.Button("Reset to defaults", id="editor-reset", variant="subtle", color="walnut", leftSection=_icon("rotate-2", 16), n_clicks=0),
    ])
    return dmc.Paper(id="editor-section", className="cb-card cb-editor", radius="lg", p="md", style=HIDDEN, children=[
        dmc.Group(gap="xs", wrap="nowrap", mb=4, children=[
            dmc.ThemeIcon(_icon("adjustments-horizontal", 18), variant="light", color="walnut", size="lg", radius="md"),
            html.H2("Edit chart", className="cb-section-title"),
        ]),
        dmc.Text("Changes redraw the chart instantly, with no AI call.", className="cb-caption", mb="sm"),
        html.Div(id="edit-error", style={"marginBottom": "var(--cb-space-sm)"}),
        dmc.Tabs(value="form", children=[
            dmc.TabsList([
                dmc.TabsTab("Form", value="form", leftSection=_icon("forms", 16)),
                dmc.TabsTab("JSON (advanced)", value="json", leftSection=_icon("braces", 16)),
            ]),
            dmc.TabsPanel(value="form", pt="md", children=dmc.Stack(gap="md", children=[
                dmc.Fieldset(legend="Chart", children=dmc.Stack(gap="sm", children=[
                    dmc.Select(id="editor-chart-type", label="Chart type", data=editor.chart_type_options(), searchable=True, allowDeselect=False),
                    dmc.TextInput(id="editor-title", label="Title"),
                ])),
                dmc.Fieldset(legend="Data", children=[
                    html.Div(id="role-pickers"),
                    dmc.Text("Columns come from your data after the chart's preparation steps (grouping, aggregation).", className="cb-caption", mt="xs"),
                ]),
                dmc.Fieldset(legend="Labels", children=dmc.SimpleGrid(cols={"base": 1, "sm": 2, "lg": 1, "xl": 2}, spacing="sm", children=[
                    dmc.TextInput(id="editor-label-x", label="X axis label"),
                    dmc.TextInput(id="editor-label-y", label="Y axis label"),
                ])),
                dmc.Fieldset(legend="Colours", children=_colour_editor()),
                footer,
            ])),
            dmc.TabsPanel(value="json", pt="md", children=dmc.Stack(gap="sm", children=[
                dmc.Textarea(id="spec-json", className="cb-json", label="Chart spec", autosize=True, minRows=10, maxRows=24,
                             description="The exact settings behind the chart. Apply to redraw."),
                dmc.Group(gap="xs", children=[dmc.Button("Apply JSON", id="apply-json", leftSection=_icon("check", 16))]),
            ])),
        ]),
    ])


def _results_section():
    return html.Div(id="result-section", style=HIDDEN, children=dmc.Stack(gap="md", children=[
        html.Div(id="result-message"),
        html.Div(id="result-suggestions"),
        html.Div(className="cb-result-grid", children=[
            dmc.Paper(id="chart-card", className="cb-card cb-chart-card", radius="lg", p="md", children=[
                html.Div(id="result-headline"),
                html.Div(id="result-adjustments"),
                dcc.Graph(id="chart-graph", figure={}, style=HIDDEN, responsive=True, config={"displaylogo": False}),
                html.Div(id="result-summary", className="cb-summary"),
            ]),
            _editor_panel(),
        ]),
    ]))


def _footer():
    return html.Footer(className="cb-footer", children=dmc.Stack(gap="md", children=[
        dmc.Divider(),
        html.Div([
            html.H3("Notes and Disclaimers"),
            html.Ul([
                html.Li("AI-generated outputs may contain errors. Users should review their data, prompts, and the chart settings to verify that visualisations accurately reflect their intended analysis. Human oversight is required before use in decision-making."),
                html.Li("Uploaded files are held temporarily on the ChaRtBot server to produce your chart and are deleted automatically after one hour. A summary of your dataset (column names, types, value ranges and a few sample rows) and your prompt are sent to Anthropic to generate the chart. ChaRtBot does not otherwise log or retain your datasets, prompts or charts."),
            ]),
        ]),
        html.Div([
            html.H3("About this project"),
            html.P("ChaRtBot is a personal project created by Deepa Shalini K to explore AI-assisted data visualisation and user-centred analytical workflows."),
            html.P([
                html.Strong("Contact: "),
                html.A("Email", href="mailto:shalini.jul97@gmail.com", target="_blank", className="cb-link"),
                " · ",
                html.A("LinkedIn", href="https://www.linkedin.com/in/deepa-shalini-273385193/", target="_blank", className="cb-link"),
            ]),
        ]),
        _copyright(),
    ]))


def _gallery_page():
    return html.Div(id="gallery-page", style=HIDDEN, children=dmc.Stack(gap="lg", children=[
        dmc.Group(gap="sm", wrap="nowrap", children=[
            _logo(40),
            html.Div([
                html.H2("Gallery", className="cb-section-title"),
                dmc.Text("Browse charts generated by ChaRtBot. Each card includes the prompt and the original dataset.", className="cb-caption"),
            ]),
        ]),
        dmc.SimpleGrid(cols={"base": 1, "sm": 2, "lg": 3}, spacing="md", **{"aria-label": "Gallery grid"}, children=[
            html.Article(className="cb-gallery-item", tabIndex=0, **{"aria-label": f"Gallery chart {i + 1}: {item['prompt'][:90]}"}, children=dmc.Card(
                className="cb-gallery-card", radius="lg", padding=0,
                children=[
                    dmc.CardSection(className="cb-gallery-thumb", children=dmc.Image(src=item["image"], alt=f"Chart thumbnail {i + 1}", fit="contain")),
                    dmc.Stack(gap="sm", p="md", children=[
                        dmc.Text(item["prompt"], size="sm", lineClamp=4),
                        dmc.Group(justify="space-between", children=[
                            dmc.Anchor("CSV", href=item["csv_link"], target="_blank" if item["csv_link"] != "#" else None, className="cb-link", size="sm", fw=500),
                            dmc.Badge(item["badge"], color="terracotta", variant="filled", size="sm") if item.get("badge") else None,
                        ]),
                    ]),
                ],
            ))
            for i, item in enumerate(GALLERY_DATA)
        ]),
        _copyright(),
    ]))


def _header():
    return html.Header(dmc.Group(justify="space-between", align="center", wrap="wrap", gap="md", children=[
        dmc.Group(gap="sm", wrap="nowrap", children=[
            _logo(40),
            html.Div([html.H1(ui_shell.APP_NAME, className="cb-title"), html.Div(ui_shell.TAGLINE, className="cb-tagline")]),
        ]),
        dmc.Group(gap="xs", wrap="wrap", children=[
            dmc.Button("New Chart", id="new-chart-button", variant="light", color="forest", leftSection=_icon("plus", 16), n_clicks=0),
            dmc.Tooltip(label="How it works", withArrow=True, children=dmc.ActionIcon(
                _icon("info-circle", 20), id="info-icon", variant="subtle", color="walnut", size="lg", n_clicks=0, **{"aria-label": "How it works"})),
            dmc.SegmentedControl(
                id="page-switch", className="cb-page-switch", value="create", color="forest",
                data=[{"value": "create", "label": "Create"}, {"value": "gallery", "label": "Gallery"}],
            ),
        ]),
    ]))


def _prompt_card():
    attach = dmc.Group(gap="xs", wrap="wrap", children=[
        dmc.Tooltip(label=f"One CSV file, up to {config.MAX_UPLOAD_MB} MB", position="bottom", withArrow=True, children=dmc.Button(
            "Choose file", id="upload-button", variant="default", leftSection=_icon("paperclip", 16), n_clicks=0)),
        html.Div(id="file-pill", className="cb-filepill is-hidden", children=[
            html.Button([_icon("file-spreadsheet", 16), html.Span(id="file-pill-name")], id="upload-replace", type="button",
                        className="cb-filepill__name", title="Replace file"),
            dmc.ActionIcon(_icon("x", 14), id="file-remove", variant="subtle", color="walnut", size="sm", radius="xl", n_clicks=0,
                           **{"aria-label": "Remove file"}),
        ]),
    ])
    status = html.Div(id="status-slot", className="cb-status", role="status", **{"aria-live": "polite"}, children=[
        html.Div(id="upload-status", className="cb-status-line is-hidden"),
        html.Div(id="run-status", className="cb-status-line", style=HIDDEN),
    ])
    return dmc.Paper(id="prompt-card", className="cb-card cb-prompt-card", radius="lg", p="md", children=[
        html.Div(className="cb-prompt-field", children=[
            _logo(40, id="prompt-avatar"),
            dmc.Textarea(
                id="prompt-textarea", disabled=True, autosize=True, minRows=3, maxRows=8, variant="unstyled",
                label="Describe the chart you want", placeholder=PROMPT_PLACEHOLDER,
                classNames={"label": "cb-sr-only", "input": "cb-prompt-textarea"},
            ),
        ]),
        dmc.Group(className="cb-toolbar", justify="space-between", align="center", gap="sm", children=[
            attach,
            dmc.Group(gap="sm", wrap="nowrap", children=[
                status,
                dmc.Button("Visualise", id="submit-button", disabled=True, n_clicks=0, size="md", leftSection=_icon("sparkles", 16)),
            ]),
        ]),
        dmc.Text("Enter to send · Shift+Enter for a new line", className="cb-hint", mt="xs"),
        dmc.Progress(id="upload-progress", className="cb-progress", value=0, size=3, radius=0, color="forest",
                     **{"aria-label": "Upload progress"}),
        html.Div(id="upload-config", style=HIDDEN, **{"data-max-mb": str(config.MAX_UPLOAD_MB)}),
    ])


def _empty_state():
    return html.Div(id="empty-state", className="cb-empty", children=dmc.Stack(gap="xs", align="center", children=[
        _logo(96, "cb-avatar cb-avatar--lg"),
        dmc.Text("Attach a CSV to begin", fw=600, size="lg"),
        dmc.Text("Then describe one chart in plain English and press Enter.", size="sm", c="dimmed"),
    ]))


def _visualizer_page():
    return html.Div(id="visualizer-page", children=dmc.Stack(gap="lg", children=[
        _prompt_card(),
        _empty_state(),
        html.Div(id="dataset-explorer"),
        html.Div(id="chart-skeleton", className="cb-skeleton is-hidden", **{"aria-hidden": "true"},
                 children=dmc.Skeleton(height=config.CHART_HEIGHT, radius="lg")),
        _results_section(),
        _footer(),
        dcc.Store(id="session-store"),
        dcc.Store(id="run-store"),
        dcc.Store(id="spec-store"),
        dcc.Store(id="columns-store"),
        dcc.Store(id="suggestions-store"),
        dcc.Store(id="usage-store"),
        dcc.Interval(id="poll", interval=POLL_MS, disabled=True, n_intervals=0),
    ]))


app.layout = dmc.MantineProvider(
    theme=ui_theme.mantine_theme(), forceColorScheme="light",
    children=html.Div(className="cb-page", children=[
        html.A("Skip to prompt", href="#prompt-textarea", className="cb-skip"),
        dmc.Container(size=1240, px={"base": "md", "sm": "xl"}, py={"base": "md", "sm": "xl"}, children=dmc.Stack(gap="lg", children=[
            _header(),
            html.Main(id="main", children=[_visualizer_page(), _gallery_page()]),
            dmc.Drawer(
                id="info-drawer", padding="lg", size="min(420px, 100vw)", position="right", children=_how_it_works(),
                title=dmc.Group(gap="sm", children=[_logo(28), dmc.Text("How it works", fw=600, size="lg")]),
            ),
        ])),
    ]),
)


# ---------------------------------------------------------------------------------------------------------------------
# Small view helpers
# ---------------------------------------------------------------------------------------------------------------------

def _status_view(label: str):
    return [dmc.Loader(type="oval", size=14, color="forest"), html.Span(label)], {"display": "flex"}


def _message_view(text: str, severity: str = "info"):
    if severity == "error":
        return [_icon("alert-circle", 16), html.Span(text, className="is-error-text")], {"display": "flex"}
    return html.Span(text), {"display": "flex"}


# Order matters: _result_outputs() and _result_values() must stay in step.
RESULT_OUTPUT_IDS = [
    ("result-section", "style"), ("result-message", "children"), ("result-suggestions", "children"),
    ("result-headline", "children"), ("result-adjustments", "children"), ("chart-graph", "figure"),
    ("chart-graph", "style"), ("chart-card", "style"), ("editor-section", "style"), ("spec-store", "data"),
    ("columns-store", "data"), ("suggestions-store", "data"), ("spec-json", "value"), ("editor-chart-type", "value"),
    ("editor-title", "value"), ("editor-colours", "data"), ("editor-label-x", "value"), ("editor-label-y", "value"),
    ("edit-error", "children"),
]


def _result_outputs(duplicate: bool = True):
    return [Output(i, p, allow_duplicate=duplicate) for i, p in RESULT_OUTPUT_IDS]


ALERT_COLOURS = {"info": "slate", "warning": "ochre", "error": "brick", "success": "moss"}
ALERT_ICONS = {"info": "info-circle", "warning": "alert-triangle", "error": "alert-circle", "success": "circle-check"}


def _alert(children, title, kind="info"):
    return dmc.Alert(children, title=title, icon=_icon(ALERT_ICONS[kind], 20), color=ALERT_COLOURS[kind], variant="light",
                     className=f"cb-alert cb-alert--{kind}")


def _result_values(result: dict):
    """Turn a serialised pipeline result into values for RESULT_OUTPUT_IDS."""
    outcome = result.get("outcome")
    message = suggestions_view = headline = adjustments = None
    suggestions = result.get("suggestions") or []

    if outcome in ("plot", "plot_adjusted") and result.get("figure"):
        if result.get("headline"):
            headline = dmc.Text(result["headline"], size="xl", fw=600, mb="xs")
        if result.get("adjustments"):
            adjustments = _alert(html.Ul([html.Li(a) for a in result["adjustments"]], style={"margin": "0", "paddingLeft": "18px"}), "Adjusted for you", "info")
        spec = result["spec"]
        labels = spec.get("labels") or {}
        return (
            SHOWN, None, None, headline, adjustments, json.loads(result["figure"]), {"width": "100%", "marginTop": "8px"},
            SHOWN, SHOWN, spec,
            result.get("columns") or [], [], editor.spec_json(spec), spec["chart_type"], spec["title"],
            editor.colours_text(spec.get("colors")), labels.get("x", ""), labels.get("y", ""), None,
        )

    if outcome == "decline":
        message = _alert(result.get("message") or "That request could not be charted.", "I can't chart that", "warning")
        if suggestions:
            suggestions_view = dmc.Stack(gap="xs", children=[
                dmc.Text("Try one of these instead:", className="cb-caption"),
                dmc.Group(gap="xs", children=[
                    dmc.Button(s["label"], id={"type": "suggestion", "index": i}, variant="light", color="forest", size="sm", radius="xl", n_clicks=0)
                    for i, s in enumerate(suggestions)
                ]),
            ])
    else:
        message = _alert(html.Div([
            html.Div(result.get("message") or "Something went wrong while building your chart."),
            html.Div("Press Visualise to try again.", className="cb-caption", style={"marginTop": "6px"}),
        ]), "Something went wrong", "error")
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


# After upload: unlock the prompt, show the attached file and what was read. The prompt stays disabled until a CSV is attached.
app.clientside_callback(
    """
    function(data) {
        if (!data || !data.session_id) {
            return [true, {}, "cb-filepill is-hidden", "", "", "cb-status-line is-hidden", "cb-empty"];
        }
        var size = "";
        if (data.size !== undefined && data.size !== null) {
            size = data.size < 1024 * 1024 ? Math.max(1, Math.round(data.size / 1024)) + " KB" : (data.size / (1024 * 1024)).toFixed(1) + " MB";
        }
        var name = data.filename + (size ? " \\u00b7 " + size : "");
        var summary = Number(data.rows).toLocaleString() + " rows \\u00b7 " + data.columns + " columns";
        return [false, {display: "none"}, "cb-filepill", name, summary, "cb-status-line is-ready", "cb-empty is-hidden"];
    }
    """,
    Output("prompt-textarea", "disabled"),
    Output("upload-button", "style"),
    Output("file-pill", "className"),
    Output("file-pill-name", "children"),
    Output("upload-status", "children"),
    Output("upload-status", "className"),
    Output("empty-state", "className"),
    Input("session-store", "data"),
)

# The Visualise button needs a file, a prompt, and no run in flight (the poll interval is only enabled while running).
# While a run is in flight it shows its loading state, the avatar pulses, and a skeleton holds the chart's place.
app.clientside_callback(
    """
    function(prompt, data, pollDisabled) {
        var ready = !!(prompt && prompt.trim() && data && data.session_id);
        var running = !pollDisabled;
        return [
            !ready || running,
            running,
            running ? "cb-card cb-prompt-card is-running" : "cb-card cb-prompt-card",
            running ? "cb-skeleton" : "cb-skeleton is-hidden",
        ];
    }
    """,
    Output("submit-button", "disabled"),
    Output("submit-button", "loading"),
    Output("prompt-card", "className"),
    Output("chart-skeleton", "className"),
    Input("prompt-textarea", "value"),
    Input("session-store", "data"),
    Input("poll", "disabled"),
)

# Show the colours list or the colour scale picker
app.clientside_callback(
    """
    function(mode) {
        var scale = mode === "scale";
        return [scale ? {display: "none"} : {display: "block"}, scale ? {display: "block"} : {display: "none"}];
    }
    """,
    Output("colour-colours-panel", "style"),
    Output("colour-scale-panel", "style"),
    Input("colour-mode", "value"),
)

# Live feedback on the JSON tab; Apply stays off while the text cannot be parsed
app.clientside_callback(
    """
    function(text) {
        var message = null;
        try {
            var value = JSON.parse(text || "");
            if (value === null || typeof value !== "object" || Array.isArray(value)) { message = "The spec must be a JSON object."; }
        } catch (error) {
            message = "Invalid JSON: " + error.message;
        }
        return [message, !!message];
    }
    """,
    Output("spec-json", "error"),
    Output("apply-json", "disabled"),
    Input("spec-json", "value"),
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
    return dmc.Accordion(
        className="cb-accordion", chevronPosition="right", variant="default",
        children=[dmc.AccordionItem([
            dmc.AccordionControl(dmc.Group(gap="xs", children=[
                dmc.Text("Explore Dataset", fw=600),
                dmc.Text(f"{len(df):,} rows, {len(df.columns)} columns; first {min(len(df), EXPLORER_ROWS)} shown", className="cb-caption"),
            ])),
            dmc.AccordionPanel(helpers.create_ag_grid(df.head(EXPLORER_ROWS).astype({c: "string" for c in df.select_dtypes("datetime").columns}))),
        ], value="dataset")],
    )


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
    values[RESULT_OUTPUT_IDS.index(("edit-error", "children"))] = _alert(message, "That change could not be applied", "error")
    return tuple(values)


@callback(
    *_result_outputs(),
    Input("apply-form", "n_clicks"),
    State("editor-chart-type", "value"),
    State("editor-title", "value"),
    State("colour-mode", "value"),
    State("colour-scale", "value"),
    State({"type": "colour", "index": ALL}, "value"),
    State("editor-label-x", "value"),
    State("editor-label-y", "value"),
    State({"type": "role", "role": ALL}, "value"),
    State({"type": "role", "role": ALL}, "id"),
    State("spec-store", "data"),
    State("session-store", "data"),
    prevent_initial_call=True,
    running=[(Output("apply-form", "loading"), True, False)],
)
def apply_form(_, chart_type, title, colour_mode, colour_scale, colour_values, label_x, label_y, role_values, role_ids, spec, session_data):
    if not spec:
        return _edit_failed("There is no chart to edit yet.")
    colours = editor.colours_from_form(colour_mode, colour_values, colour_scale)
    bad = editor.invalid_colours(colours)
    if bad:
        return _edit_failed(f"{', '.join(repr(c) for c in bad)}: {COLOUR_ERROR} Nothing was changed.")
    by_role = {i["role"]: v for i, v in zip(role_ids, role_values)}
    return _apply(editor.apply_form(spec, chart_type, title, colours, label_x, label_y, by_role), session_data)


@callback(
    *_result_outputs(),
    Input("apply-json", "n_clicks"),
    State("spec-json", "value"),
    State("session-store", "data"),
    prevent_initial_call=True,
    running=[(Output("apply-json", "loading"), True, False)],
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
        return dmc.Text("This chart type uses every numeric column, so there are no columns to pick.", className="cb-caption")
    return dmc.SimpleGrid(cols={"base": 1, "sm": 2, "lg": 1, "xl": 2}, spacing="sm", children=pickers)


@callback(
    Output("role-pickers", "children", allow_duplicate=True),
    Output("editor-chart-type", "value", allow_duplicate=True),
    Output("editor-title", "value", allow_duplicate=True),
    Output("editor-label-x", "value", allow_duplicate=True),
    Output("editor-label-y", "value", allow_duplicate=True),
    Input("editor-reset", "n_clicks"),
    State("spec-store", "data"),
    State("columns-store", "data"),
    prevent_initial_call=True,
)
def reset_form(n_clicks, spec, columns):
    """Throw away unapplied edits: the form goes back to the chart as it is drawn. The colours follow in rebuild_colour_rows."""
    if not n_clicks or not spec:
        return (no_update,) * 5
    labels = spec.get("labels") or {}
    return build_role_pickers(spec["chart_type"], columns, spec), spec["chart_type"], spec.get("title", ""), labels.get("x", ""), labels.get("y", "")


@callback(
    Output("colour-rows", "children"),
    Output("colour-mode", "value"),
    Output("colour-scale", "value"),
    Output("colour-scale", "data"),
    Input("editor-colours", "data"),
    Input("colour-add", "n_clicks"),
    Input({"type": "colour-remove", "index": ALL}, "n_clicks"),
    Input("editor-reset", "n_clicks"),
    State({"type": "colour", "index": ALL}, "value"),
    State("spec-store", "data"),
    prevent_initial_call=True,
)
def rebuild_colour_rows(colours_text, _add, remove_clicks, _reset, current, spec):
    """The colour pickers. A new chart, or Reset, shows the spec's colours exactly as written (a CSS name stays a name);
    Add and remove keep what is typed in the other rows."""
    trigger = ctx.triggered_id
    values = list(current or [])
    if trigger == "colour-add":
        values = values[:MAX_CHART_COLOURS - 1] + [""]
    elif isinstance(trigger, dict) and trigger.get("type") == "colour-remove":
        if not any(remove_clicks or []) or trigger["index"] >= len(values):
            return (no_update,) * 4
        values.pop(trigger["index"])
    else:
        mode, values, scale = editor.colour_form_state(editor.parse_colours(colours_text if trigger == "editor-colours" else editor.colours_text((spec or {}).get("colors"))))
        return [_colour_row(i, v) for i, v in enumerate(values)], mode, scale, editor.scale_options(scale)
    return [_colour_row(i, v) for i, v in enumerate(values)], no_update, no_update, no_update


@callback(
    Output({"type": "colour", "index": ALL}, "error"),
    Input({"type": "colour", "index": ALL}, "value"),
    prevent_initial_call=True,
)
def check_colours(values):
    """Tell the user at once when a colour box holds something Plotly cannot draw."""
    return [COLOUR_ERROR if v and v.strip() and editor.invalid_colours(v) else None for v in values or []]


@callback(
    Output("session-store", "data", allow_duplicate=True),
    Output("run-store", "data", allow_duplicate=True),
    Output("poll", "disabled", allow_duplicate=True),
    Output("prompt-textarea", "value", allow_duplicate=True),
    Output("run-status", "style", allow_duplicate=True),
    Output("result-section", "style", allow_duplicate=True),
    Output("upload-status", "className", allow_duplicate=True),
    Input("new-chart-button", "n_clicks"),
    Input("file-remove", "n_clicks"),
    State("session-store", "data"),
    prevent_initial_call=True,
)
def reset(new_chart_clicks, remove_clicks, session_data):
    """Start over, or remove the attached file: drop the uploaded data now rather than waiting for the hourly clean-up."""
    if not (new_chart_clicks or remove_clicks):
        return (no_update,) * 7
    if session_data and session.exists(session_data.get("session_id")):
        session.delete_session(session_data["session_id"])
    return None, None, True, "", HIDDEN, HIDDEN, "cb-status-line is-hidden"


@callback(
    Output("visualizer-page", "style"),
    Output("gallery-page", "style"),
    Output("new-chart-button", "style"),
    Input("page-switch", "value"),
    prevent_initial_call=True,
)
def switch_pages(page):
    """Switch between the Create and Gallery pages."""
    if page == "gallery":
        return HIDDEN, SHOWN, HIDDEN
    return SHOWN, HIDDEN, {}


if __name__ == "__main__":
    app.run(debug=True)
