import dash
from dash import callback, Input, Output, State, ctx, html
import dash_mantine_components as dmc

from utils import chartbot_dataset_layout, prompt, helpers

dash.register_page(__name__, path='/chartbot/amazon-purchases', name="Amazon Purchases 2021 (Sample)", order=4)

DATA_FILE_PATH = helpers.get_app_file_path("data", "amazon-purchases-2021-sample-5k.csv")

BUTTON_PROMPT1_ID = "amazon-purchases-prompt1"
BUTTON_PROMPT2_ID = "amazon-purchases-prompt2"
SUBMIT_BUTTON_ID = "amazon-purchases-submit-button"

STARTER_PROMPTS_DICTIONARY = {
    BUTTON_PROMPT1_ID: {
        "label": "Purchase amount per day of the week",
        "text": "Depict the sum of the purchase amount per day of the week using a heatmap. The X-axis should represent the months, labeled with month names, and the Y-axis should represent the days of the week. Use color to depict the purchase amounts, with the X-axis ordered chronologically by both days and months."
    },
    BUTTON_PROMPT2_ID: {
        "label": "General trends",
        "text": """Create a total of four visualizations, (2 rows, 2 columns) which display:
1. Top 5 Categories by Quantity
2. Top 5 Categories by Price
3. Average Purchase Price per State
4. State-wise Quantity Distribution
"""
    }
}

layout, df = chartbot_dataset_layout.chartbot_common(
    "Amazon Purchases 2021 (Sample)",
    DATA_FILE_PATH,
    {key: value["label"] for key, value in STARTER_PROMPTS_DICTIONARY.items()},
    "amazon-purchases-textarea",
    SUBMIT_BUTTON_ID,
    "amazon-purchases-chartbot-output",
    "amazon-purchases-python-content-output",
    "amazon-purchases-download-html",
    "amazon-purchases-html-buffer"
)

@callback(
    Output("amazon-purchases-textarea", "value"),
    Input("amazon-purchases-prompt1", "n_clicks"),
    Input("amazon-purchases-prompt2", "n_clicks")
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
    Output("amazon-purchases-chartbot-output", "children"),
    Output("amazon-purchases-python-content-output", "children"),
    Output("amazon-purchases-download-html", "style"),
    Output("amazon-purchases-html-buffer", "data"),
    Output(SUBMIT_BUTTON_ID, "loading"),
    Input(SUBMIT_BUTTON_ID, "n_clicks"),
    State("amazon-purchases-textarea", "value"),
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
    Output("amazon-purchases-download-html", "href"),
    Input("amazon-purchases-html-buffer", "data")
)
def download_html(encoded):
    if encoded:
        return f"data:text/html;base64,{encoded}"
    return None