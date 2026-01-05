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

from utils import prompt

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
    local_variables = {}

    try:
        exec(code, {}, local_variables)

    except Exception as e:
        try:
            result_output = prompt.get_python_exception_response(code, str(e))
            return display_response(result_output, file_name)
        except Exception as api_error:
            # If the API call fails, raise the error to be handled by display_response
            raise api_error

    return local_variables["fig"]

def display_response(response, file_name):
    try:
        code_block_match = re.search(r"```(?:[Pp]ython)?(.*?)```", response, re.DOTALL)
        #print(code_block_match)

        if code_block_match:
            code_block = code_block_match.group(1).strip()
            cleaned_code = re.sub(r'(?m)^\s*fig\.show\(\)\s*$', '', code_block)

            try:
                fig = get_fig_from_code(cleaned_code, file_name)

                buffer = io.StringIO()
                fig.write_html(buffer)
                html_bytes = buffer.getvalue().encode()
                encoded = b64encode(html_bytes).decode()

                return dcc.Graph(figure=fig), response, {"display": "block"}, encoded, False

            except AttributeError as e:
                return html.Div([
                    html.Br(),
                    dmc.Alert("The code generated has errors, please try again.", title="Error", color="red")
                ]), None, {"display": "none"}, None, False
        
        else:
            return "", response, {"display": "none"}, None, False
            
    except Exception as e:
        # Handle API errors gracefully
        error_message = str(e)
        return html.Div([
            html.Br(),
            dmc.Alert(error_message, title="API Error", color="red")
        ]), None, {"display": "none"}, None, False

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