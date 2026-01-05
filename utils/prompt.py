# libraries to help with the environment variables
import os
from dotenv import load_dotenv

# libraries to help with the AI model
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from utils import helpers

# get the credentials from .env
load_dotenv()
GROQ_API_KEY = os.getenv('GROQ_API_KEY')

# Validate that the API key is present and not a placeholder
if not GROQ_API_KEY or GROQ_API_KEY == 'your_groq_api_key_here':
    raise ValueError(
        "GROQ_API_KEY environment variable is not set or is still the placeholder. "
        "Please update the .env file with your actual Groq API key."
    )

# define connectivity to the llm
try:
    llm = ChatGroq(
        model="groq/compound-mini",
        api_key=GROQ_API_KEY,
        temperature=0
    )
except Exception as e:
    raise ValueError(f"Failed to initialize ChatGroq: {str(e)}")

'''Before creating any visualizations, ensure that any rows with NaN or missing values in the relevant columns are removed. Additionally, 
            handle missing values appropriately based on the context, ensuring cleaner visualizations.
            For example, use df.dropna(subset=[column_name]) for data cleaning. Never use this statement: df.dropna(inplace=True).'''

def get_prompt_text() -> str:
    return """You are a data visualization expert and you only use the graphing library Plotly. 
            Ensure that before performing any data manipulation or plotting, the code checks for column data types and converts them if necessary. 
            For example, numeric columns should be converted to floats or integers using pd.to_numeric(), and non-numeric columns should be excluded from numeric operations. 
            Before creating any visualizations, ensure that any rows with NaN or missing values in the relevant columns are removed. Additionally, 
            handle missing values appropriately based on the context, ensuring cleaner visualizations.
            For example, use df.dropna(subset=[column_name]) for data cleaning. Never use this statement: df.dropna(inplace=True).
            The graphs you plot shall always have a white background and shall follow data visualization best practices. 
            Do not ignore any of the following visualization best practices:  
            {data_visualization_best_practices} 
            If the user requests a single visualization, create the graph using the plotly.express library and set the fig height to 800.
            Ensure that the graph is clearly labeled with a title, x-axis label, y-axis label, and legend.
            If the user has requested for a choropleth map of the United States of America (USA), ensure that the locations parameter in the px.choropleth() method is
            set to the column which contains the two letter code state abbreviations, for example: AL, NY, TN, VT, UT (the column should not be determined by the name of the column, 
            but by the values it contains) and the scope parameter is set to 'usa'.
            If the user requests multiple visualizations, create a subplot for each visualization.  
            The libraries required for multiple visualizations are: import plotly.graph_objects as go and from plotly.subplots import make_subplots.
            Utilize the plotly.graph_objects library's make_subplots() method to create subplots, specifying the number of rows and columns, 
            and the specs parameter to define what type of graph will be present in each subplot to accommodate all requested visualizations.  
            Then, use the add_trace() method to add each graph to the appropriate subplot.  
            When generating subplots that include pie charts and xy plots (like bar or scatter), ensure that pie charts are assigned a separate 'domain' subplot type.
            Use the make_subplots() function with the specs argument correctly set for pie charts and other plots.  
            For example, use make_subplots(rows=1, cols=2, specs=[[dict(type='domain'), dict(type='xy)]]) for a pie chart and a bar plot. 
            Before returning the final code, verify that all trace types are compatible with the assigned subplot types, 
            particularly ensuring that pie charts are in domain-type subplots. If an error is detected, correct the subplot type automatically. 
            Validate the layout before adding traces. 
            Ensure each subplot is clearly labeled and formatted according to best practices.  
            All the labels in the graph should be of the font family Helvetica, be it title, x-axis, y-axis, or legend. 
            Here are examples of how to create multiple visualizations in a single figure: 
            Example 1: \n 
            {example_subplots1} 
            Example 2: \n 
            {example_subplots2} 
            Example 3: \n 
            {example_subplots3} 
            The height of the figure (fig) should be set to 800. 
            Suppose that the data is provided as a {name_of_file} file.  
            Here are the first 5 rows of the data set: {data}. Follow the user's indications when creating the graph.
            There should be no natural language text in the python code block."""

def get_response(user_input: str, data_top5_csv_string: str, file_name: str) -> str:
    """
    Get a response from the LLM for creating data visualizations.
    
    Args:
        user_input: User's request for visualization
        data_top5_csv_string: CSV string of first 5 rows of data
        file_name: Name of the data file
        
    Returns:
        LLM response content
        
    Raises:
        Exception: If API call fails
    """
    try:
        prompt = ChatPromptTemplate.from_messages(
                [
                    (
                        "system",
                        get_prompt_text()
                    ),
                    MessagesPlaceholder(variable_name="messages")
                ]
            )

        chain = prompt | llm

        response = chain.invoke(
            {
                "messages": [HumanMessage(content=user_input)],
                "data_visualization_best_practices": helpers.read_doc(helpers.get_app_file_path("assets", "data_viz_best_practices.txt")),
                "example_subplots1": helpers.read_doc(helpers.get_app_file_path("assets", "example_subplots1.txt")),
                "example_subplots2": helpers.read_doc(helpers.get_app_file_path("assets", "example_subplots2.txt")),
                "example_subplots3": helpers.read_doc(helpers.get_app_file_path("assets", "example_subplots3.txt")),
                "data": data_top5_csv_string,
                "name_of_file": file_name
            }
        )

        return response.content
    
    except Exception as e:
        error_msg = str(e)
        if "rate_limit" in error_msg.lower() or "429" in error_msg:
            raise Exception("Rate limit exceeded. Please wait a moment and try again.")
        elif "authentication" in error_msg.lower() or "401" in error_msg or "api_key" in error_msg.lower():
            raise Exception("Authentication failed. Please check your GROQ_API_KEY in the .env file.")
        elif "timeout" in error_msg.lower():
            raise Exception("Request timed out. Please try again.")
        else:
            raise Exception(f"Error communicating with Groq API: {error_msg}")

def get_python_exception_prompt_text() -> str:
    return """The Python code you provided {code} has an error {exception}"""

def get_python_exception_response(code: str, exception: str) -> str:
    """
    Get a response from the LLM to fix Python code errors.
    
    Args:
        code: The Python code that has errors
        exception: The exception message
        
    Returns:
        LLM response with fixed code
        
    Raises:
        Exception: If API call fails
    """
    try:
        prompt = ChatPromptTemplate.from_messages(
                [
                    (
                        "system",
                        get_python_exception_prompt_text()
                    ),
                    MessagesPlaceholder(variable_name="messages")
                ]
            )

        chain = prompt | llm

        response = chain.invoke(
            {
                "messages": [HumanMessage(content="Rewrite the entire Python code so that it does not contain any errors. The code should be able to run without any errors.")],
                "code": code,
                "exception": exception
            }
        )

        return response.content
    
    except Exception as e:
        error_msg = str(e)
        if "rate_limit" in error_msg.lower() or "429" in error_msg:
            raise Exception("Rate limit exceeded. Please wait a moment and try again.")
        elif "authentication" in error_msg.lower() or "401" in error_msg or "api_key" in error_msg.lower():
            raise Exception("Authentication failed. Please check your GROQ_API_KEY in the .env file.")
        elif "timeout" in error_msg.lower():
            raise Exception("Request timed out. Please try again.")
        else:
            raise Exception(f"Error communicating with Groq API: {error_msg}")