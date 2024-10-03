import dash
from dash import html, _dash_renderer
import dash_mantine_components as dmc
import dash_bootstrap_components as dbc
from dash import dcc, callback, Output, Input
 
_dash_renderer._set_react_version("18.2.0")

from utils import components

app = dash.Dash(__name__, use_pages=True, external_stylesheets=[dbc.themes.BOOTSTRAP])

header = dmc.Flex(
    [
        dmc.Image(
            src="http://geneaipilot.thermofisher.com/assets/tfs.png",
            #src=helpers.get_app_file_path("assets", "tfs.png"),
            h=35, w=185, className="ps-3 position-absolute top-50 start-0 translate-middle-y"
        ),
        dmc.Anchor("EmPower.AI", size="xl", fw=530, 
                                    href="/", underline="never", c="black",
                                    style={"margin-left": 210},
                                    className="position-absolute top-50 start-0 translate-middle-y"),
    ],
    direction={"base": "column", "sm": "row"},
    gap={"base": "sm", "sm": "lg"},
    justify={"sm": "center"},
)

left_nav_bar = html.Div(
    [        
        dcc.Location(id='url', refresh=True),
        dmc.NavLink(
            label="Overview",
            href="/",
            id="nav-overview"
        ),
        dmc.NavLink(
            label="ChaRtBot",
            childrenOffset=28,
            opened=True,
            children=[
                dmc.NavLink(label="USA Presidential Elections (1976-2020)", description="Sample dataset", href="/chartbot/us-elections", id="nav-us-elections"),
                dmc.NavLink(label="English Women's Football Matches (2011-2024)", description="Sample dataset", href="/chartbot/football", id="nav-football"),
                dmc.NavLink(label="Amazon Purchases 2021 (Sample)", description="Sample dataset", href="/chartbot/amazon-purchases", id="nav-amazon-purchases"),                
                #dmc.NavLink(label="Space Missions (2000-2022)", description="Sample dataset", href="/chartbot/space-missions", id="nav-space-missions"),                
                dmc.NavLink(label="Upload your data", href="/chartbot", id="nav-upload"),
            ],
        ),
        dmc.NavLink(
            label="Product roadmap",
            href="/product-roadmap",
            id="nav-roadmap",
        ),
        dmc.NavLink(
            label="FAQs",
            href="/faqs",
            id="nav-faqs",
        )
    ], 
    id="navbar",
    style={"width": 240, "margin-top": 10, "margin-left": 10, "font-weight": "bold"}
)

aside = html.Div(
    [
        dmc.Title("On this page", order=4, style={'padding-bottom': 10, "fontFamily": "Helvetica"}),
        components.aside_link("Dataset", "#dataset", "bx:data"),
        components.aside_link("Chart", "#chart", "healthicons:chart-line"),
        components.aside_link("Python code", "#python-code", "ph:code")
    ], style={"padding-top": 100, "margin-left": 50}
)

app_shell = dmc.AppShell(
    [
        dcc.Location(id='current-page'),
        dmc.AppShellHeader(header),
        dmc.AppShellNavbar(left_nav_bar),
        dmc.AppShellAside(aside, id="shell-aside", withBorder=False),
        dmc.AppShellMain([dash.page_container]),
    ],
    header={"height": 70},
    padding="xl",
    navbar={
        "width": 260,
        "breakpoint": "sm",
        "collapsed": {"mobile": True},
    },
    aside={
        "width": 300,
        "breakpoint": "xl",
    },
    id="app-shell"
)

app.layout = dmc.MantineProvider([app_shell])

@callback(
    Output("app-shell", "aside"),
    Input("current-page", "pathname")
)
def toggle_aside(pathname):
    if pathname == "/":
        return {"width": 0}
    return {"width": 300}

@callback(
    Output("nav-overview", "style"),
    Output("nav-us-elections", "style"),
    Output("nav-football", "style"),
    Output("nav-amazon-purchases", "style"),
    #Output("nav-space-missions", "style"),
    Output("nav-upload", "style"),
    Output("nav-roadmap", "style"),
    Output("nav-faqs", "style"),
    Input("url", "pathname")
)
def update_navlink_styles(pathname):
    style = {"backgroundColor": "#FFFFFF"}
    active_style = {"backgroundColor": "#EEEEEE"}

    return [
        active_style if pathname == "/" else style,
        active_style if pathname == "/chartbot/us-elections" else style,
        active_style if pathname == "/chartbot/football" else style,
        active_style if pathname == "/chartbot/amazon-purchases" else style,
        #active_style if pathname == "/chartbot/space-missions" else style,
        active_style if pathname == "/chartbot" else style,
        active_style if pathname == "/product-roadmap" else style,
        active_style if pathname == "/faqs" else style
    ]

if __name__ == "__main__":
    app.run_server(debug=False)