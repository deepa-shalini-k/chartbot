import dash
from dash import html
import dash_mantine_components as dmc
import dash_bootstrap_components as dbc

from utils import components

dash.register_page(__name__, path='/', name='Overview', order=1)

layout = dbc.Container([
    dbc.Col([
        dmc.Title("EmPower.AI - A cost-effective reporting ChaRtBot", className="app-title"),
        html.Hr(),
        dmc.Text("Like a ChatBot, wherein the user can upload a CSV file and enter a prompt, or ask a question.",
                 size="xl"),
        dmc.Text("Unlinke a ChatBot which responds in plain text, this ChaRtBot will generate data visualizations (charts) in response to the user's query.",
                 size="xl"),                

        html.Br(),

        dmc.Group([
            components.summary_card("Try the ChaRtBot", "Test the ChaRtBot with popular pre-defined datasets or upload your own .csv or .xlsx data.", isButtonMenu=True),

            components.summary_card("Roadmap for EmPower.AI", "Check out the product roadmap for EmPower.AI and how it can help Thermo Fisher Scientific Inc."),

            components.summary_card("FAQs", "Check out the answers to some of the Frequently Asked Questions regarding EmPower.AI."),     

        ], justify="center"),       
    ])
])