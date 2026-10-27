"""The page around the Dash app: head tags, icons, social-card tags, and the design tokens injected as CSS custom properties."""
import json

from flask import Response

from chartbot import ui_theme

APP_NAME = "ChaRtBot"
TAGLINE = "Upload your data, describe the chart, and voila!"
DESCRIPTION = "Upload a CSV, describe a chart in plain English, and get an interactive, colour-blind-friendly Plotly chart."
UPDATE_TITLE = "ChaRtBot · working…"
LOGO_SRC = "/assets/brand/brain-circuit-square.svg"
LOGO_ALT = "ChaRtBot logo"
OG_IMAGE = "/assets/og-image.png"

ICONS = [
    {"src": "/assets/icon-192.png", "sizes": "192x192", "type": "image/png"},
    {"src": "/assets/icon-512.png", "sizes": "512x512", "type": "image/png"},
]

_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
{%metas%}
<title>{%title%}</title>
<meta name="description" content="__DESCRIPTION__">
<meta name="theme-color" content="__THEME_COLOUR__">
<link rel="icon" href="/assets/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" type="image/png" sizes="32x32" href="/assets/favicon-32.png">
<link rel="apple-touch-icon" sizes="180x180" href="/assets/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<meta property="og:type" content="website">
<meta property="og:title" content="__NAME__">
<meta property="og:description" content="__DESCRIPTION__">
<meta property="og:image" content="__OG_IMAGE__">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="__NAME__">
<meta name="twitter:description" content="__DESCRIPTION__">
<meta name="twitter:image" content="__OG_IMAGE__">
<style id="cb-tokens">
__TOKENS__</style>
{%css%}
</head>
<body>
{%app_entry%}
<footer>
{%config%}
{%scripts%}
{%renderer%}
</footer>
</body>
</html>
"""


def index_string() -> str:
    return (_TEMPLATE
            .replace("__DESCRIPTION__", DESCRIPTION)
            .replace("__THEME_COLOUR__", ui_theme.COLOURS["primary"])
            .replace("__NAME__", APP_NAME)
            .replace("__OG_IMAGE__", OG_IMAGE)
            .replace("__TOKENS__", ui_theme.css_root()))


def register(server) -> None:
    """Serve the web app manifest, built from the tokens so its colours cannot drift from the app's."""
    @server.route("/site.webmanifest")
    def webmanifest():
        return Response(json.dumps(ui_theme.manifest(APP_NAME, ICONS)), mimetype="application/manifest+json")
