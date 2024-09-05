import dash
from dash import html, _dash_renderer
import dash_mantine_components as dmc
import dash_bootstrap_components as dbc
 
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
            href="/",
            active=True
        ),
        dmc.NavLink(
            label="ChaRtBot",
            #leftSection=get_icon(icon="tabler:fingerprint"),
            childrenOffset=28,
            opened=True,
            children=[
                dmc.NavLink(label="English Women's Football Matches (2011 - 2024)", description="Demo data", href="/chartbot/football"),
                dmc.NavLink(label="US Presidential Elections (1976-2020)", description="Demo data", href="/chartbot/us-elections"),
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
    style={"width": 240, "margin-top": 10, "margin-left": 10, "font-weight": "bold"}
)

app_shell = dmc.AppShell(
    [
        dmc.AppShellHeader(header),
        dmc.AppShellNavbar(left_nav_bar),
        dmc.AppShellMain([dash.page_container]),
    ],
    header={"height": 70},
    padding="xl",
    zIndex=1400,
    navbar={
        "width": 260,
        "breakpoint": "sm",
        "collapsed": {"mobile": True},
    },
)

app.layout = dmc.MantineProvider([app_shell])

if __name__ == "__main__":
    app.run_server(debug=True)