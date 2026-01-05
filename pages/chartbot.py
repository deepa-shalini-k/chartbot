import dash
from dash_iconify import DashIconify
import dash_mantine_components as dmc
from dash import html, dcc, callback, Input, Output, State

import pandas as pd
from utils import prompt, helpers

dash.register_page(__name__, path='/chartbot', name="ChaRtBot", order=6)

UPLOAD_COMPONENT_STYLE = {
                            'width': '100%',
                            'height': '60px',
                            'lineHeight': '60px',
                            'borderColor': '#A5A5AE',
                            'borderWidth': '1px',
                            'borderStyle': 'dashed',
                            'borderRadius': '10px',
                            'textAlign': 'center',
                            'marginTop': '10px',
                            'fontFamily': 'Helvetica',
                            'fontWeight': 'bold',
                        }

layout = html.Div([
    dcc.Store(id="html-buffer"),

    dmc.Title("Upload your data", id="dataset", order=1, style={'fontFamily': 'Helvetica'}),

    dcc.Upload(
        id='upload-data',
        children=html.Div([
            DashIconify(icon="icon-park-outline:upload-two", color="#70707A", height=40),
            html.A("Select a file", style={"text-decoration": "none", "color": "#0092F3"}),
            " or drag and drop here"
        ]),
        style=UPLOAD_COMPONENT_STYLE,
        accept=".csv, .xls", multiple=True
    ),

    html.Br(),

    html.Div(id='output-grid'),

    dmc.Group([
        dmc.Textarea(placeholder="Type the prompt here ...", id="textarea", size="lg", w=1170),
        dmc.Button("Submit", id="submit-button", color="#E71316", className="float-end")
    ]),

    dmc.Text(id="chart", style={"scrollMarginTop": "60px"}),
    html.Div(id="chartbot-output"),
    html.A(
        dmc.Tooltip(
            multiline=True,
            w=200,
            label="""Download the visualization as an HTML file.
            The downloaded file can then be opened in a web browser to view the visualization.
            It can also be embedded in a SharePoint site and shared with others in your team.""",
            position="right",
            withArrow=True,
            arrowSize=6,
            children=[dmc.Button("Download as HTML", color="#54545C")],
            className="float-end"
        ),
        id="download-html",
        download="plotly_graph.html",
        style={"display": "none"}
    ),
    dmc.Text(id="python-code", style={"scrollMarginTop": "80px"}),
    dcc.Markdown(id="python-content-output")
])

@callback(
    Output("output-grid", "children"),
    Input("upload-data", "contents"),
    State("upload-data", "filename")
)
def update_grid(list_of_contents, list_of_names):
    if list_of_contents is not None:
        children = [
            helpers.parse_contents(c, n) for c, n in 
            zip(list_of_contents, list_of_names)
        ]

        return children
    
@callback(
    Output("submit-button", "loading", allow_duplicate=True),
    Input("submit-button", "n_clicks"),
    prevent_initial_call=True
)
def update_submit_loading(n_clicks):
    if n_clicks != None:
        return True
    else:
        return False
    
@callback(
    Output("chartbot-output", "children"),
    Output("python-content-output", "children"),
    Output("download-html", "style"),
    Output("html-buffer", "data"),
    Output("submit-button", "loading"),
    Input("submit-button", "n_clicks"),
    State("textarea", "value"),
    State("stored-data", "data"),
    State("stored-file-name", "data"),
    prevent_initial_call=True
)
def create_graph(n_clicks, user_prompt, file_data, file_name):
    if n_clicks is None:
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update
    
    else:
        try:
            df = pd.DataFrame(file_data)
            df_5_rows = df.head(5)
            data_top5_csv_string = df_5_rows.to_csv(index=False)

            helpers.save_dataframe_to_current_path(df, file_name)

            result_output = prompt.get_response(user_prompt, data_top5_csv_string, file_name)

            return helpers.display_response(result_output, file_name)
        
        except Exception as e:
            error_message = str(e)
            return html.Div([
                html.Br(),
                dmc.Alert(error_message, title="Error", color="red")
            ]), None, {"display": "none"}, None, False

@callback(
    Output("download-html", "href"),
    Input("html-buffer", "data")
)
def download_html(encoded):
    if encoded:
        return f"data:text/html;base64,{encoded}"
    return None