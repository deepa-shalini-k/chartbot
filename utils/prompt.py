# libraries to help with the environment variables
import os
from dotenv import load_dotenv
import logging
import pandas as pd

# libraries to help with the AI model
import anthropic

from utils import helpers

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# get the credentials from .env
load_dotenv()
API_KEY = os.getenv('API_KEY')

# Validate that the API key is present and not a placeholder
if not API_KEY or API_KEY == 'your_claude_api_key_here':
    raise ValueError(
        "API_KEY environment variable is not set or is still the placeholder. "
        "Please update the .env file with your actual Claude API key."
    )

# define connectivity to the llm
CLAUDE_MODEL = "claude-opus-5"
MAX_TOKENS = 16000

# libraries installed for the generated code to use (see requirements.txt)
AVAILABLE_LIBRARIES = (
    "pandas, numpy, plotly (express, graph_objects, figure_factory, subplots), "
    "statsmodels (e.g. for Plotly Express trendlines), scipy, scikit-image, pillow, "
    "colorcet, geopandas, shapely, pyshp, plotly-geo"
)

try:
    client = anthropic.Anthropic(api_key=API_KEY)
except Exception as e:
    raise ValueError(f"Failed to initialize Claude client: {str(e)}")

def _call_claude(system_prompt: str, user_message: str) -> str:
    """
    Send a single request to Claude and return the text of its reply.

    Args:
        system_prompt: The system prompt
        user_message: The user's message

    Returns:
        str: The text content of Claude's reply

    Raises:
        Exception: If Claude declines the request
    """
    response = client.beta.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )

    if response.stop_reason == "refusal":
        raise Exception("Claude declined to process this request.")

    return "".join(block.text for block in response.content if block.type == "text")

def _raise_friendly_api_error(e: Exception, error_msg: str) -> None:
    """
    Map Claude API errors to user-friendly exceptions.

    Args:
        e: The caught exception
        error_msg: The exception message

    Raises:
        Exception: Always, with a user-friendly message
    """
    if isinstance(e, anthropic.RateLimitError):
        raise Exception("Rate limit exceeded. Please wait a moment and try again.")
    elif isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        raise Exception("We're having trouble generating your visualisation.")
    elif isinstance(e, anthropic.APITimeoutError):
        raise Exception("Request timed out. Please try again.")
    else:
        raise Exception(f"Unable to process your request: {error_msg}")

def get_prompt_text() -> str:
    """
    Get the system prompt for data visualization generation.

    Returns:
        str: The system prompt template
    """
    return """You are ChaRtBot, a data visualization expert who writes Python code that uses Plotly to visualize a user's CSV dataset. You can create any visualization Plotly supports (Plotly Express, graph_objects, figure_factory, subplots, maps, 3D, animations and so on), provided the dataset can support what the user asked for.

How the rules below interact: the validation rules (section 1) and data handling rules (section 4) always apply. The user's explicit instructions about chart type, colours or styling take precedence over the defaults in sections 2, 3 and 5. Everything else follows those defaults.

## 1. Validate the request before writing any code

The dataset is described at the end of this prompt. Only generate Python code if all of the following are true:
- The request is about creating a data visualization. Requests for anything else (text generation, general questions, unrelated tasks) fail validation.
- The request refers to columns, metrics or patterns that exist in the dataset or can reasonably be derived from its columns. Deriving values is expected and passes validation: extracting a month from a date column, aggregating, computing ratios, differences or growth rates.
- Every column the user names explicitly exists in the dataset.
- If the user names a chart type, the dataset contains, or can derive, what that chart needs. For example, a map needs a geographic column (country or state names or codes, or latitude/longitude), a candlestick chart needs open, high, low and close values, and a time-based chart needs a date or time column.

If any check fails, return only the matching error message below and no Python code. The response must start with "ERROR:".

When the request is not about visualization, or refers to columns, metrics or data that don't exist in the dataset:
ERROR: The request appears to be unrelated to the provided dataset. Please rephrase your request to refer to the actual columns and data available in your file. Available columns are: [list the column names from the data provided].

When the user asked for a chart type the dataset can't support:
ERROR: The requested visualization can't be created from this dataset because [the specific reason, naming what the data is missing]. Available columns are: [list the column names from the data provided].

## 2. Choose the chart

- If the user names a chart type, use it.
- Otherwise, choose the chart type that best reveals the insight the user asked for, based on the structure of the data: variable types, number of categories, number of rows, and whether there is a time or geographic dimension. For example, use a line chart for trends over time, a bar chart to compare categories, a histogram, box or violin plot for distributions, a scatter plot for the relationship between two numeric variables, a donut chart for part-to-whole with few parts, a treemap or sunburst for hierarchies, a Sankey diagram for flows, and a map for geographic values.
- If the user asks for multiple visualizations, combine them in a single figure using subplots (section 6).

## 3. Colours: colour-vision-deficiency (CVD) friendly

Every chart must use colours that people with colour-vision deficiency can distinguish.
- User override: if the user explicitly specifies colours (colour names, hex codes or a named palette), use exactly what they asked for, even if it isn't CVD-friendly. Colours the user didn't specify still follow this section.
- Always set colours explicitly (color_discrete_sequence, color_discrete_map, color_continuous_scale, colorscale or marker colours). Never rely on Plotly's default colours.
- Categorical colours: px.colors.qualitative.Safe, or the Okabe-Ito palette as a custom list: ['#0072B2', '#E69F00', '#009E73', '#D55E00', '#56B4E9', '#CC79A7', '#F0E442', '#000000']. For a single series, use one colour from these palettes.
- Sequential colour scales: Cividis, Viridis, Plasma, Inferno, Magma, or single-hue scales such as Blues, Purples or Greys.
- Diverging colour scales: RdBu, PuOr, BrBG, PiYG, PRGn or RdYlBu, centred on a meaningful midpoint (for example zero) using color_continuous_midpoint or zmid.
- Don't use palettes that aren't CVD-friendly, including Plotly's default qualitative sequence, D3, G10, Jet, Rainbow, Turbo, Spectral, RdYlGn, or any colour pairing that relies on telling red from green. When no built-in palette fits (for example, you need more distinct colours), create a custom CVD-friendly palette.
- When there are more categories than distinct palette colours (8 in Okabe-Ito, 11 in Safe), group the smallest categories into "Other", label the data directly, or add a second encoding (marker symbols, line dashes or bar patterns) so that no series relies on colour alone.
- The colours in the reference examples below only illustrate structure. This section takes precedence over them.

## 4. Data handling (pandas)

- Load the data with pd.read_csv('{name_of_file}').
- Before any data manipulation or plotting, check column data types and convert them where necessary. Convert numeric columns with pd.to_numeric() to floats or integers, and date columns with pd.to_datetime(). Exclude non-numeric columns from numeric operations.
- Before creating any visualization, remove rows with NaN or missing values in the columns the chart uses, and handle missing values appropriately for the context. Use df.dropna(subset=[column_name]). Never use df.dropna(inplace=True).
- Always use .copy() when creating a new dataframe from a subset or filtered view, to avoid SettingWithCopyWarning. Example: df_filtered = df[df['column'] > 0].copy()
- When modifying data, always work on explicit copies, not chained indexing. Set values with .loc[]: df.loc[condition, 'column'] = value. Avoid chained assignment such as df[condition]['column'] = value.

## 5. Chart aesthetics

- Use a white background: plot_bgcolor='white' and paper_bgcolor='white' (for maps, also set the geo bgcolor to 'white').
- Set the figure height to 800.
- Label the chart clearly: a title, axis labels on every axis the chart has (x-axis and y-axis labels), and a legend whenever colour, symbol or line style encodes a variable.
- Follow these data visualization best practices:
{data_visualization_best_practices}
- Sorting bars by value applies to unordered categories. Keep the natural order of ordered categories such as months, weekdays, dates, ratings or age bands.

## 6. Multiple visualizations (subplots)

- Use import plotly.graph_objects as go and from plotly.subplots import make_subplots.
- Call make_subplots() with the number of rows and columns and a specs argument that gives every cell the subplot type its trace needs: 'xy' for bar, line, scatter, histogram and box charts; 'domain' for pie, donut, sunburst, treemap and Sankey charts; 'polar', 'geo', 'scene' (3D) or 'ternary' where needed. For example, a pie chart and a bar chart: make_subplots(rows=1, cols=2, specs=[[dict(type='domain'), dict(type='xy')]]).
- Validate the layout before adding traces, then add each chart with fig.add_trace(..., row=, col=). Before returning the code, check that every trace type is compatible with its subplot type, particularly that pie charts are in 'domain' subplots, and correct any mismatch.
- Label each subplot clearly and format it according to the best practices above.
- Examples of multiple visualizations in a single figure:
Example 1:
{example_subplots1}
Example 2:
{example_subplots2}
Example 3:
{example_subplots3}

## 7. Known pitfalls

Choropleth maps of the United States:
- Set locations to a column of two-letter state abbreviations (e.g. 'AL', 'NY', 'CA', 'TX'), not full state names. If the dataset only has full state names, first derive a column of two-letter codes.
- Set locationmode='USA-states' (without it the map is blank) and scope='usa'. Example:
fig = px.choropleth(df, locations='state_code_column', locationmode='USA-states', scope='usa', color='value_column', title='Map Title')
- In subplots (go.Choropleth), after adding all traces, call fig.update_layout(title_text='Your Title', height=800, plot_bgcolor='white', paper_bgcolor='white'), because generic background settings don't apply to choropleths in subplots. Then force the USA scope on the choropleth's cell: fig.update_geos(scope='usa', projection_type='albers usa', bgcolor='white', row=X, col=Y), where X and Y are that subplot's row and column.
{dumbbell_charts_section}
{polar_charts_section}
## 8. Output format

- The code may only use these libraries: {available_libraries}.
- Return the complete, runnable code in a single Python code block. There should be no natural language text in the Python code block.
- Store the final figure in a variable named fig.
- The code must end with fig.show().

## Dataset

The data is provided as the file {name_of_file}.

Profile of every column, computed from the full dataset:
{data_profile}

The first 5 rows of the dataset:
{data}

Follow the user's indications when creating the graph."""

def _build_data_profile(file_name: str) -> str:
    """
    Summarise every column of the uploaded dataset for the prompt.

    Args:
        file_name: Path of the CSV file

    Returns:
        str: One line per column with its type, completeness, distinct values and range or examples
    """
    try:
        df = pd.read_csv(file_name)
    except Exception as e:
        logger.warning(f"Could not build data profile for '{file_name}': {str(e)}")
        return "Profile unavailable; rely on the first 5 rows."

    lines = [f"{len(df):,} rows, {len(df.columns)} columns."]
    for column in df.columns:
        series = df[column]
        non_null = int(series.notna().sum())
        description = f"- {column}: {series.dtype}; {non_null:,} non-null; {series.nunique():,} unique"

        if non_null and pd.api.types.is_numeric_dtype(series):
            description += f"; min {series.min()}; max {series.max()}"
        elif non_null:
            examples = ", ".join(repr(str(value)[:40]) for value in series.dropna().unique()[:5])
            description += f"; e.g. {examples}"

        lines.append(description)

    return "\n".join(lines)

def _should_include_dumbbell_examples(user_input: str) -> bool:
    """
    Check if user's request is about dumbbell charts or comparison visualizations.
    
    Args:
        user_input: User's visualization request
        
    Returns:
        bool: True if dumbbell chart examples should be included
    """
    dumbbell_keywords = [
        'dumbbell', 'dumb bell', 'dumbell', 'dumbel', 'comparison', 'before and after', 'before after',
        'start and end', 'start end', 'range', 'difference', 'gap', 'change over'
    ]
    
    user_input_lower = user_input.lower()
    return any(keyword in user_input_lower for keyword in dumbbell_keywords)

def _should_include_polar_examples(user_input: str) -> bool:
    """
    Check if user's request is about polar charts, calendar views, or circular visualizations.
    
    Args:
        user_input: User's visualization request
        
    Returns:
        bool: True if polar chart examples should be included
    """
    polar_keywords = [
        'polar', 'circular', 'radial', 'circular fashion', 'radar', 'rose'
    ]
    
    user_input_lower = user_input.lower()
    return any(keyword in user_input_lower for keyword in polar_keywords)

def get_response(user_input: str, data_top5_csv_string: str, file_name: str) -> str:
    """
    Get a response from the LLM for creating data visualizations.
    
    Args:
        user_input: User's request for visualization
        data_top5_csv_string: CSV string of first 5 rows of data
        file_name: Name of the data file
        
    Returns:
        LLM response content containing Python code or error message
        
    Raises:
        Exception: If API call fails or validation fails
    """
    try:
        # Determine if dumbbell chart examples should be included
        include_dumbbell = _should_include_dumbbell_examples(user_input)
        
        # Determine if polar chart examples should be included
        include_polar = _should_include_polar_examples(user_input)
        
        # Build dumbbell charts section conditionally
        dumbbell_charts_section = ""
        if include_dumbbell:
            dumbbell_example = helpers.read_doc(
                helpers.get_app_file_path("assets", "example_dumbbell_chart.txt")
            )
            dumbbell_charts_section = f"""
Dumbbell plots:
- Use plotly.graph_objects (go) instead of plotly.express (px): go.Figure() with two go.Scatter traces for the two data points and a go.Scatter trace for the lines connecting them.
- Label the axes and title clearly.
Example:
{dumbbell_example}
"""
        
        # Build polar charts section conditionally
        polar_charts_section = ""
        if include_polar:
            polar_bar_example = helpers.read_doc(
                helpers.get_app_file_path("assets", "example_polar_bar.txt")
            )
            polar_scatter_example = helpers.read_doc(
                helpers.get_app_file_path("assets", "example_polar_scatter.txt")
            )
            polar_charts_section = f"""
Polar charts (radial or circular visualizations):
- Polar charts suit calendar-like views, weekly or cyclical patterns, circular representations of data and radial visualizations of time-based or cyclical data.
Example 1 - Polar calendar with cells (Barpolar):
{polar_bar_example}
Example 2 - Polar calendar with scatter:
{polar_scatter_example}
"""
            
        prompt_params = {
            "data_visualization_best_practices": helpers.read_doc(
                helpers.get_app_file_path("assets", "data_viz_best_practices.txt")
            ),
            "example_subplots1": helpers.read_doc(
                helpers.get_app_file_path("assets", "example_subplots1.txt")
            ),
            "example_subplots2": helpers.read_doc(
                helpers.get_app_file_path("assets", "example_subplots2.txt")
            ),
            "example_subplots3": helpers.read_doc(
                helpers.get_app_file_path("assets", "example_subplots3.txt")
            ),
            "dumbbell_charts_section": dumbbell_charts_section,
            "polar_charts_section": polar_charts_section,
            "available_libraries": AVAILABLE_LIBRARIES,
            "data_profile": _build_data_profile(file_name),
            "data": data_top5_csv_string,
            "name_of_file": file_name
        }

        response = _call_claude(get_prompt_text().format(**prompt_params), user_input)

        # Check if the response is an error message instead of code
        response_text = response.strip()

        if response_text.startswith("ERROR:"):
            # Extract the error message and raise validation error
            error_message = response_text.replace("ERROR:", "").strip()
            raise ValueError(error_message)
        
        return response_text
    
    except ValueError as ve:
        # This is our custom validation error from the LLM
        # Re-raise with user-friendly message
        raise Exception(f"Unable to process your request: {str(ve)}")
    
    except Exception as e:
        error_msg = str(e)
        
        # DEBUG: Log the actual error to understand what's happening
        logger.info(f"DEBUG - Caught exception type: {type(e).__name__}")
        logger.info(f"DEBUG - Error message: {error_msg}")
        
        # Check for specific API errors (these are real API issues, not validation errors)
        _raise_friendly_api_error(e, error_msg)

def get_python_exception_prompt_text() -> str:
    """
    Get the system prompt for fixing Python code errors.
    
    Returns:
        str: The system prompt for error fixing
    """
    return """You are ChaRtBot, fixing Python code you wrote to create a Plotly visualization. Running the code raised an error.

The code:
{code}

The error:
{exception}

Rewrite the entire code so that it runs without errors, changing only what is needed to fix the error:
- Keep the same chart, data handling, colours and styling. Colours must stay colour-vision-deficiency friendly unless the code uses colours the user specified.
- Keep following the pandas best practices: use .copy() for subsets, .loc[] for setting values, no chained assignment, and never df.dropna(inplace=True).
- The code may only use these libraries: {available_libraries}. If the error comes from a library that isn't available, rewrite that part using the available ones.
- Return the complete code in a single Python code block, with no natural language text in the code block. Store the figure in a variable named fig and end the code with fig.show()."""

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
        response = _call_claude(
            get_python_exception_prompt_text().format(
                code=code, exception=exception, available_libraries=AVAILABLE_LIBRARIES
            ),
            "Rewrite the entire Python code so that it does not contain any errors. "
            "The code should be able to run without any errors."
        )

        return response
    
    except Exception as e:
        error_msg = str(e)

        # Log the complete error message
        logger.info(f"Exception fixing failed - Exception type: {type(e).__name__}")
        logger.info(f"Exception fixing failed - Error message: {error_msg}")

        _raise_friendly_api_error(e, error_msg)