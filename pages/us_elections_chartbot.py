import dash
from dash import callback, Input, Output, State, ctx, html
import dash_mantine_components as dmc

from utils import chartbot_dataset_layout, prompt, helpers

dash.register_page(__name__, path='/chartbot/us-elections', name="USA Presidential Elections (1976-2020)", order=2)

DATA_FILE_PATH = helpers.get_app_file_path("data", "1976-2020_president.csv")

BUTTON_PROMPT1_ID = "us-elections-prompt1"
BUTTON_PROMPT2_ID = "us-elections-prompt2"
BUTTON_PROMPT3_ID = "us-elections-prompt3"
SUBMIT_BUTTON_ID = "us-elections-submit-button" 

STARTER_PROMPTS_DICTIONARY = {
    BUTTON_PROMPT1_ID: {
        "label": "Percentage of votes per state",
        "text": "Create a choropleth map of the USA which displays the percentage of votes per state for DEMOCRAT in all the years given in the dataset, by adding a year frame."
    },
    BUTTON_PROMPT2_ID: {
        "label": "Percentage of total votes",
        "text": "Display the percentage of total votes received by each candidate in the DEMOCRAT (blue) and REPUBLICAN (red) parties in the year 1980 in a pie chart."
    },
    BUTTON_PROMPT3_ID: {
        "label": "Who won in each state",
        "text": "Create a choropleth map of only the USA for the year 2008 which colours the states based on which candidate won in them, either Democrat (blue) or Republican (red). Add the candidate name in the tooltip."
    }
}

layout, df = chartbot_dataset_layout.chartbot_common(
    "USA Presidential Elections (1976 - 2020)",
    DATA_FILE_PATH,
    {key: value["label"] for key, value in STARTER_PROMPTS_DICTIONARY.items()},
    "us-elections-textarea",
    SUBMIT_BUTTON_ID,
    "us-elections-chartbot-output",
    "us-elections-python-content-output",
    "us-elections-download-html",
    "us-elections-html-buffer"
)

@callback(
    Output("us-elections-textarea", "value"),
    Input("us-elections-prompt1", "n_clicks"),
    Input("us-elections-prompt2", "n_clicks"),
    Input("us-elections-prompt3", "n_clicks")
)
def update_prompt1_in_textarea(n_clicks1, n_clicks2, n_clicks3):
    if n_clicks1 or n_clicks2 or n_clicks3:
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
    Output("us-elections-chartbot-output", "children"),
    Output("us-elections-python-content-output", "children"),
    Output("us-elections-download-html", "style"),
    Output("us-elections-html-buffer", "data"),
    Output(SUBMIT_BUTTON_ID, "loading"),
    Input(SUBMIT_BUTTON_ID, "n_clicks"),
    State("us-elections-textarea", "value"),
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
    Output("us-elections-download-html", "href"),
    Input("us-elections-html-buffer", "data")
)
def download_html(encoded):
    if encoded:
        return f"data:text/html;base64,{encoded}"
    return None