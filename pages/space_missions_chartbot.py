import dash
from dash import callback, Input, Output, State, ctx, html
import dash_mantine_components as dmc

from utils import chartbot_dataset_layout, prompt, helpers

dash.register_page(__name__, path='/chartbot/space-missions', name="Space Missions (2000-2022)", order=5)

DATA_FILE_PATH = helpers.get_app_file_path("data", "space_missions_data.csv")

BUTTON_PROMPT1_ID = "space-missions-prompt1"
BUTTON_PROMPT2_ID = "space-missions-prompt2"
SUBMIT_BUTTON_ID = "space-missions-submit-button"

STARTER_PROMPTS_DICTIONARY = {
    BUTTON_PROMPT1_ID: {
        "label": "Top 5 companies analysis",
        "text": """Create a total of three visualizations which display:
1. Percentage of mission statuses
2. The top 5 companies with the most missions
3. The top 5 companies which have spent the most money on missions"""
    },
    BUTTON_PROMPT2_ID: {
        "label": "Correlation between Price and Mission status",
        "text": "Create a graph to visualize the correlation between the Price and Mission status columns in a heatmap. The visualization should be grouped by Company"
    }
}

layout, df = chartbot_dataset_layout.chartbot_common(
    "Space Missions (2000 - 2022)",
    DATA_FILE_PATH,
    {key: value["label"] for key, value in STARTER_PROMPTS_DICTIONARY.items()},
    "space-missions-textarea",
    SUBMIT_BUTTON_ID,
    "space-missions-chartbot-output",
    "space-missions-python-content-output",
    "space-missions-download-html",
    "space-missions-html-buffer"
)

@callback(
    Output("space-missions-textarea", "value"),
    Input("space-missions-prompt1", "n_clicks"),
    Input("space-missions-prompt2", "n_clicks")
)
def update_prompt1_in_textarea(n_clicks1, n_clicks2):
    if n_clicks1 or n_clicks2:
        button_clicked = ctx.triggered_id
        return STARTER_PROMPTS_DICTIONARY[button_clicked]["text"]

@callback(
    Output(SUBMIT_BUTTON_ID, "loading", allow_duplicate=True),
    Input(SUBMIT_BUTTON_ID, "n_clicks"),
    prevent_initial_call=True
)
def update_submit_loading(n_clicks):
    if n_clicks != None:
        return True
    else:
        return False
    
@callback(
    Output("space-missions-chartbot-output", "children"),
    Output("space-missions-python-content-output", "children"),
    Output("space-missions-download-html", "style"),
    Output("space-missions-html-buffer", "data"),
    Output(SUBMIT_BUTTON_ID, "loading"),
    Input(SUBMIT_BUTTON_ID, "n_clicks"),
    State("space-missions-textarea", "value"),
    prevent_initial_call=True
)
def create_graph(_, user_prompt):
    try:
        df_5_rows = df.head(5)
        data_top5_csv_string = df_5_rows.to_csv(index=False)

        result_output = prompt.get_response(user_prompt, data_top5_csv_string, DATA_FILE_PATH)

        return helpers.display_response(result_output, DATA_FILE_PATH)
    
    except Exception as e:
        error_message = str(e)
        return html.Div([
            html.Br(),
            dmc.Alert(error_message, title="Error", color="red")
        ]), None, {"display": "none"}, None, False

@callback(
    Output("space-missions-download-html", "href"),
    Input("space-missions-html-buffer", "data")
)
def download_html(encoded):
    if encoded:
        return f"data:text/html;base64,{encoded}"
    return None