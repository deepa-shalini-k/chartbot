import pandas as pd

from dash import html, dcc
import dash_ag_grid as dag
import dash_mantine_components as dmc
import dash_bootstrap_components as dbc

from utils import components

def chartbot_common(
        page_title: str,
        csv_file_path: str,
        starter_prompts: dict,
        prompt_textarea_id: str,
        submit_button_id: str,
        chartbot_output_id: str,
        python_content_id: str,
        download_html_button_id: str,
        html_buffer_id: str              
    ) -> tuple:
    df = pd.read_csv(csv_file_path)

    starter_prompts_list = list()

    for key, value in starter_prompts.items():
        starter_prompts_list.append(components.button_with_prompt(key, value))

    layout = html.Div([
        dcc.Store(id=html_buffer_id),

        dmc.Title(page_title, id="dataset", order=1, style={'fontFamily': 'Helvetica'}),

        html.Br(),

        dag.AgGrid(
            rowData=df.to_dict("records"),
            columnDefs=[{"field": col} for col in df.columns],
            defaultColDef={"filter": True, "sortable": True, "resizable": True},
            style={'fontFamily': 'Helvetica'}
        ),

        html.Br(),

        dmc.Group(starter_prompts_list, justify="center"),

        html.Br(),

        dmc.Group([
            dmc.Textarea(placeholder="Type the prompt here ...", id=prompt_textarea_id, size="lg", w=1170),
            dmc.Button("Submit", id=submit_button_id, color="#E71316", className="float-end")
        ]),

        dbc.Spinner([
            dmc.Text(id="chart", style={"scrollMarginTop": "60px"}),
            html.Div(id=chartbot_output_id),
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
                id=download_html_button_id,
                download="plotly_graph.html",
                style={"display": "none"}
            ),
            dmc.Text(id="python-code", style={"scrollMarginTop": "80px"}),
            dcc.Markdown(id=python_content_id)
        ], color="#E71316")       

    ])

    return layout, df