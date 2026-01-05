import dash
from dash import callback, Input, Output, State, ctx, html
import dash_mantine_components as dmc

from utils import chartbot_dataset_layout, prompt, helpers

dash.register_page(__name__, path='/chartbot/football', name="English Women's Football Matches (2011-2024)", order=3)

DATA_FILE_PATH = helpers.get_app_file_path("data", "ewf_appearances.csv")

BUTTON_PROMPT1_ID = "ewf-prompt1"
BUTTON_PROMPT2_ID = "ewf-prompt2"
SUBMIT_BUTTON_ID = "ewf-submit-button"

STARTER_PROMPTS_DICTIONARY = {
    BUTTON_PROMPT1_ID: {
        "label": "Top 5 teams analysis",
        "text": """Create a total of three visualizations: 
1. The top 5 teams with the most wins 
2. The top 5 teams with the most points 
3. The top 5 teams with the highest attendance"""
    },
    BUTTON_PROMPT2_ID: {
        "label": "Attendance trend",
        "text": "Scatter plot wherein the x-axis is team name, y-axis is opponent name and the size of each marker is the attendance"
    }
}

layout, df = chartbot_dataset_layout.chartbot_common(
    "English Women's Football Matches (2011 - 2024)",
    DATA_FILE_PATH,
    {key: value["label"] for key, value in STARTER_PROMPTS_DICTIONARY.items()},
    "ewf-textarea",
    SUBMIT_BUTTON_ID,
    "ewf-chartbot-output",
    "ewf-python-content-output",
    "ewf-download-html",
    "ewf-html-buffer"
)

@callback(
    Output("ewf-textarea", "value"),
    Input("ewf-prompt1", "n_clicks"),
    Input("ewf-prompt2", "n_clicks")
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
    Output("ewf-chartbot-output", "children"),
    Output("ewf-python-content-output", "children"),
    Output("ewf-download-html", "style"),
    Output("ewf-html-buffer", "data"),
    Output(SUBMIT_BUTTON_ID, "loading"),
    Input(SUBMIT_BUTTON_ID, "n_clicks"),
    State("ewf-textarea", "value"),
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
    Output("ewf-download-html", "href"),
    Input("ewf-html-buffer", "data")
)
def download_html(encoded):
    if encoded:
        return f"data:text/html;base64,{encoded}"
    return None