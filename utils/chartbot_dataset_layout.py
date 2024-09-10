import pandas as pd

from dash import html, dcc
import dash_ag_grid as dag
import dash_mantine_components as dmc
import dash_bootstrap_components as dbc

from utils import components

def chartbot_common(
        page_title: str,
        csv_file_path: str,
        starter_prompt_1_id: str,
        starter_prompt_1: str,
        starter_prompt_2_id: str,
        starter_prompt_2: str,
        prompt_textarea_id: str,
        submit_button_id: str,
        chartbot_output_id: str,
        python_content_id: str      
    ) -> tuple:
    df = pd.read_csv(csv_file_path)

    layout = html.Div([
        dmc.Title(page_title, id="dataset", order=1, style={'fontFamily': 'Helvetica'}),

        html.Br(),

        dag.AgGrid(
            rowData=df.to_dict("records"),
            columnDefs=[{"field": col} for col in df.columns],
            defaultColDef={"filter": True, "sortable": True, "resizable": True},
            style={'fontFamily': 'Helvetica'}
        ),

        html.Br(),

        dmc.Group([
            components.button_with_prompt(starter_prompt_1_id, starter_prompt_1),
            components.button_with_prompt(starter_prompt_2_id, starter_prompt_2),
        ], justify="center"),

        html.Br(),

        dmc.Group([
            dmc.Textarea(placeholder="Type the prompt here ...", id=prompt_textarea_id, size="lg", w=1470),
            dmc.Button("Submit", id=submit_button_id, color="#E71316", className="float-end")
        ]),

        dbc.Spinner([
            dmc.Text(id="chart", style={"scrollMarginTop": "60px"}),
            html.Div(id=chartbot_output_id),
            dmc.Text(id="python-code", style={"scrollMarginTop": "80px"}),
            dcc.Markdown(id=python_content_id)
        ], color="#E71316")       

    ])

    return layout, df