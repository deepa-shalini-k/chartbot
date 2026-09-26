---
title: ChaRtBot
emoji: 📊
sdk: docker
app_file: app.py
pinned: true
---

# ChaRtBot 📊

**Upload your data, describe the chart, and voila!**

ChaRtBot is a web application that transforms natural language descriptions into interactive data visualisations using Plotly. Simply upload your CSV file, describe what you want to see, and let AI generate the visualisation code for you.

## What is ChaRtBot?

ChaRtBot leverages large language models (LLMs) to generate Python code for creating data visualisations based on user prompts. It bridges the gap between data analysis intent and implementation, making it easier for users to explore and visualise their data without writing code from scratch.

### Key Features

- **Natural Language Interface**: Describe your visualisation needs in plain English
- **CSV Data Upload**: Upload your own datasets for instant analysis
- **AI-Powered Code Generation**: Automatically generates Plotly visualisation code
- **Interactive Visualisations**: All charts are fully interactive using Plotly
- **Gallery of Examples**: Browse pre-made visualisations for inspiration
- **Code Review**: View and download the generated Python code
- **Export Options**: Download visualisations as HTML or static images

## How It Works

1. **Upload Data**: Choose a CSV file containing your dataset
2. **Write Prompt**: Describe your visualisation using natural language (e.g., "Create a heatmap of weekly sales by month")
3. **Generate**: AI analyses your data and prompt, then generates appropriate Plotly code
4. **Review**: Examine the generated visualisation and code
5. **Export**: Download as interactive HTML or static image

## Technology Stack

- **Frontend**: Dash with Dash Mantine Components
- **Visualisation**: Plotly
- **AI Model**: Claude Opus 5 via the Claude API (Anthropic Python SDK)
- **Data Processing**: Pandas, NumPy
- **Deployment**: Docker-ready
