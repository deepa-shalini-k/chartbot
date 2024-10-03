import dash
from dash import html, dcc
import dash_mantine_components as dmc
import dash_bootstrap_components as dbc

from utils import components

dash.register_page(__name__, path='/', name='Overview', order=1)

layout = dbc.Container([
    dbc.Col([

        dmc.Title("EmPower.AI - A cost-effective reporting ChaRtBot", className="app-title"),
        html.Hr(),          

        html.Div([
            dcc.Markdown("### _**Talk to your data, and watch it come to life in charts!**_"),
            html.Br(),
            dmc.Text("EmPower.AI transforms the way you interact with data. It's a cost-effective reporting ChaRtBot. A ChaRtBot is like a ChatBot, wherein the user can upload a CSV file and enter a prompt, or ask a question. Unlinke a ChatBot which responds in plain text, this ChaRtBot will generate data visualizations.", size="xl"),
            dmc.Text("A simple PowerBI dashboard with clean data and few visuals can take 2-4 hours, a medium complexity dashboard which requires data transformations can take 4-8 hours, and a complex dashboard can take 1-3 days. With EmPower.AI, you can get the same results in a matter of seconds.", size="xl"),
            dmc.Text("No more sifting through spreadsheets — just ask, and ChaRtBot delivers charts tailored to your needs.", size="xl"),
            dmc.Text(["Plus, ", dmc.Mark("you can download and embed these charts as HTML in SharePoint, eliminating the need for expensive PowerBI premium subscriptions.", color="lime")], size="xl"),
        ]),
        
        html.Br(),

        dmc.Group([
            components.summary_card("Try the ChaRtBot", "Test the ChaRtBot with popular sample datasets or upload your own .csv or .xlsx data.", isButtonMenu=True),

            components.summary_card("Roadmap for EmPower.AI", "Check out the product roadmap for EmPower.AI and how it can help Thermo Fisher Scientific Inc."),

            components.summary_card("FAQs", "Check out the answers to some of the Frequently Asked Questions regarding EmPower.AI."),     

        ], justify="center"),       
    ])
])