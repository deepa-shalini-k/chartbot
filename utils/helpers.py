import os
import pandas as pd
from dash import html, dcc
import dash_mantine_components as dmc

# ilibraries to help upload files and parse the contents of the files
import io
import re
import base64
from base64 import b64encode

# libraries to help with the Dash app, layout, and callbacks
import dash_ag_grid as dag

# Add logging import
import logging

# Configure logging
logging.basicConfig(level=logging.ERROR)
logger = logging.getLogger(__name__)

# Function to get the path of a file in the app source code
def get_app_file_path(directory_name: str, file_name: str) -> str:
    return os.path.join(os.path.dirname(__file__), "..", directory_name, file_name)

# Function to read the content of a file
def read_doc(file_path: str) -> str:
    file = open(file_path, "r")
    lines = file.readlines()
    file.close()

    return "".join(lines)

# Function to get the figure from the code
def get_fig_from_code(code, file_name):
    # a single namespace, so functions and lambdas in the code can see its top-level imports
    local_variables = {}

    try:
        exec(code, local_variables)

    except Exception as e:
        # Raise the exception to be handled by the caller
        # Don't call display_response here as it would cause incorrect return value count
        raise e

    return local_variables["fig"]

def extract_code(response):
    """Pull the Python code block out of an LLM response, without fig.show() calls.

    Returns None when the response contains no code block.
    """
    code_block_match = re.search(r"```(?:[Pp]ython)?(.*?)```", response, re.DOTALL)
    if not code_block_match:
        return None
    code_block = code_block_match.group(1).strip()
    return re.sub(r'(?m)^\s*fig\.show\(\)\s*$', '', code_block).strip()

def render_figure(code, file_name):
    """Execute generated code and return (dcc.Graph, base64-encoded standalone HTML).

    Raises whatever the generated code raises, so the caller can ask for a correction.
    """
    fig = get_fig_from_code(code, file_name)

    buffer = io.StringIO()
    fig.write_html(buffer)
    encoded = b64encode(buffer.getvalue().encode()).decode()

    return dcc.Graph(figure=fig), encoded

# Function to parse the contents of the uploaded file
def parse_contents(contents, filename):
    _, content_string = contents.split(",")
    decoded = base64.b64decode(content_string)

    try:
        if 'csv' in filename:
            df = pd.read_csv(io.StringIO(decoded.decode('utf-8')))

        elif 'xls' in filename:
            df = pd.read_excel(io.BytesIO(decoded))

    except Exception as e:
        print(e)

        return html.Div([
            "There was an error processing this file."
        ])
    
    return html.Div([
        html.H5(filename),
        dag.AgGrid(
            rowData=df.to_dict("records"),
            columnDefs=[{"field": col} for col in df.columns],
            defaultColDef={"filter": True, "sortable": True, "resizable": True},
        ),
        dcc.Store(id='stored-data', data=df.to_dict("records")),
        dcc.Store(id='stored-file-name', data=filename),

        html.Br()
    ])

# Function to save the dataframe to the current path
def save_dataframe_to_current_path(df: pd.DataFrame, filename: str) -> None:
    if os.path.exists(filename):
        return
    
    if 'csv' in filename:
        df.to_csv(filename, index=False)

    elif 'xls' in filename:
        df.to_excel(filename, index=False)

def create_ag_grid(df):
    """
    Create a Dash AG Grid component for data exploration.
    
    Args:
        df: pandas DataFrame
        
    Returns:
        dag.AgGrid component
    """
    return dag.AgGrid(
        id="data-explorer-grid",
        rowData=df.to_dict("records"),
        columnDefs=[{
            "field": col,
            "filter": True,
            "sortable": True,
            "resizable": True,
            "floatingFilter": True
        } for col in df.columns],
        defaultColDef={
            "filter": True,
            "sortable": True,
            "resizable": True,
            "minWidth": 100
        },
        dashGridOptions={
            "pagination": True,
            "paginationPageSize": 10,
            "paginationPageSizeSelector": [10, 20, 50, 100],
            "animateRows": True
        },
        style={"height": "400px", "width": "100%"},
        className="ag-theme-alpine"
    )