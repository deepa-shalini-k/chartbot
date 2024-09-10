import dash
from dash_iconify import DashIconify
from dash import html, _dash_renderer
import dash_mantine_components as dmc
import dash_bootstrap_components as dbc
from dash import dcc, callback, Output, Input
 
_dash_renderer._set_react_version("18.2.0")

app = dash.Dash(__name__, use_pages=True, external_stylesheets=[dbc.themes.BOOTSTRAP])

header = dmc.Flex(
    [
        dmc.Image(src="http://geneaipilot.thermofisher.com/assets/tfs.png",
            h=35, w=185, className="ps-3 position-absolute top-50 start-0 translate-middle-y"),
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
        dmc.NavLink(
            label="Overview",
            href="/"
        ),
        dmc.NavLink(
            label="ChaRtBot",
            #leftSection=get_icon(icon="tabler:fingerprint"),
            childrenOffset=28,
            opened=True,
            children=[
                dmc.NavLink(label="English Women's Football Matches (2011 - 2024)", description="Demo data", href="/chartbot/football"),
                dmc.NavLink(label="USA Presidential Elections (1976-2020)", description="Demo data", href="/chartbot/us-elections"),
                dmc.NavLink(label="Space Missions (2000 - 2022)", description="Demo data", href="/chartbot/space-missions"),
                dmc.NavLink(label="Amazon Purchases 2021 Sample", description="Demo data", href="/chartbot/amazon-purchases"),
                dmc.NavLink(label="Upload your data", href="/chartbot")
            ],
        ),
        dmc.NavLink(
            label="Product roadmap"
        ),
        dmc.NavLink(
            label="FAQs",
            href="/faqs",
        )
    ], 
    id="navbar",
    style={"width": 240, "margin-top": 10, "margin-left": 10, "font-weight": "bold"}
)

aside = html.Div(
    [
        dmc.Title("On this page", order=4, style={'padding-bottom': 10}),
        dmc.NavLink(label="Dataset", href="#dataset", leftSection=DashIconify(icon="bx:data", height=20)),
        dmc.NavLink(label="Chart", href="#chart", leftSection=DashIconify(icon="healthicons:chart-line", height=20)),
        dmc.NavLink(label="Python code", href="#python-code", leftSection=DashIconify(icon="ph:code", height=20)),
    ], style={"padding-top": 20, "margin-left": 10, 'fontFamily': 'Helvetica'}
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

if __name__ == "__main__":
    app.run_server(debug=True)