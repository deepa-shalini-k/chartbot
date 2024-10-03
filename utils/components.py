from dash import html
from dash_iconify import DashIconify
import dash_mantine_components as dmc

def aside_link(
        label: str,
        href: str,
        icon: str
    ) -> html.Div:
    return html.Div(
        dmc.Group([
            DashIconify(icon=icon, color="#A5A5AE", height=20),
            html.A(label, href=href, style={"text-decoration": "none", "color": "#A5A5AE", "font-weight": "bold"})
        ])
    )

def summary_card(
        title: str,
        description: str,
        isButtonMenu: bool = False
    ) -> dmc.Card:
    if isButtonMenu:
        return dmc.Card([
            dmc.CardSection([
                dmc.Text(title, size="xl", fw=500),
                dmc.Divider(variant="solid"),
                dmc.Space(h="sm"),
                dmc.Text(description, size="sm"),
                dmc.Space(h="md"),
                dmc.Menu([
                    dmc.MenuTarget(dmc.Button("Get Started", color="#E71316", className="float-end")),
                    dmc.MenuDropdown([                        
                        dmc.MenuItem("USA Presidential Elections (1976-2020)", href="/chartbot/us-elections"),
                        dmc.MenuItem("English Women's Football Matches (2011-2024)", href="/chartbot/football"),
                        dmc.MenuItem("Amazon Purchases 2021 (Sample)", href="/chartbot/amazon-purchases"),
                        #dmc.MenuItem("Space Missions (2000-2022)", href="/chartbot/space-missions"),                        
                        dmc.MenuItem("Upload your data", href="/chartbot")
                    ])
                ])
            ], style={"margin": 10})                    
        ], withBorder=True, radius="md", w=320)
    
    else:
        return dmc.Card([
            dmc.CardSection([
                dmc.Text(title, size="xl", fw=500),
                dmc.Divider(variant="solid"),
                dmc.Space(h="sm"),
                dmc.Text(description, size="sm"),
                dmc.Space(h="md"),
                dmc.Button("Get Started", color="#E71316", className="float-end")
            ], style={"margin": 10})                    
        ], withBorder=True, radius="md", w=320)
    
def button_with_prompt(
        identity: str,
        prompt: str
    ) -> dmc.Button:
    return dmc.Button(prompt, id=identity, color="gray", variant="outline", radius="md")
