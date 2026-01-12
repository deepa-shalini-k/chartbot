# ChaRtBot - Data Visualization Assistant

A single-page Dash application that helps users visualize their CSV data using natural language prompts powered by AI.

## Features

- **Simple, Clean UI**: Modern design with gradient backgrounds and smooth animations
- **CSV File Upload**: Easy drag-and-drop or click-to-upload functionality (CSV files only)
- **Natural Language Prompts**: Describe the visualization you want in plain English
- **AI-Powered Visualizations**: Automatically generates Plotly charts based on your data and prompts
- **Download Charts**: Export generated visualizations as standalone HTML files
- **Error Handling**: Comprehensive error handling for file uploads, API calls, and data processing

## How to Use

1. **Start the App**:
   ```bash
   source .venv/bin/activate
   python app.py
   ```

2. **Upload Your Data**: Click "Choose file" and select a CSV file

3. **Enter Your Prompt**: Describe the visualization you want, e.g.:
   - "Create a bar chart showing the top 10 values"
   - "Make a scatter plot with X vs Y"
   - "Show me a pie chart of category distribution"

4. **Submit**: Click the Submit button to generate your visualization

5. **Download** (Optional): Download the generated chart as an HTML file

## Technical Details

### Structure
- **app.py**: Main application file with all callbacks and layout
- **utils/prompt.py**: LLM integration for generating visualization code
- **utils/helpers.py**: Helper functions for processing data and displaying results
- **assets/custom.css**: Custom styling matching the design specifications

### Callbacks
1. **File Upload**: Validates CSV files, stores data in memory
2. **Submit**: Validates prompt and data, calls LLM, generates visualizations
3. **Download**: Provides HTML export functionality

### Error Handling
- CSV file validation
- Missing prompt validation
- Missing file validation
- API error handling
- Code execution error handling

## Requirements

See requirements in the Python environment. Main dependencies:
- Dash
- Plotly
- Pandas
- LangChain (for LLM integration)
- Dash Mantine Components