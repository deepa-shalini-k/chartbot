"""Design tokens for the app's own interface (not for the charts: chart data colours live in chartbot/theme.py).

This is the ONLY place a UI colour is written down. Change one hex here and the Mantine theme and the generated CSS custom
properties both follow; assets/custom.css and the scripts only ever say var(--cb-...). Nothing here may be used as a chart
series colour.
"""
import re

# ------------------------------------------------------------------------------------------------ colour tokens
# name -> hex. Roles in the comments; README has the same table.
COLOURS = {
    "primary": "#2F4A3A",          # Forest green: main buttons, active tab, focus ring, links
    "primary_hover": "#253B2E",
    "primary_pressed": "#1D2F24",
    "secondary": "#6B4A33",        # Walnut brown: secondary buttons, heading accents, icons
    "accent": "#B4583A",           # Terracotta: sparingly (call-to-action highlight, key badges, progress shimmer)
    "sage": "#8FA58A",             # soft fills, selected rows, hover washes
    "sand": "#E2D8C5",             # borders
    "hairline": "#ECE4D3",         # dividers
    "cream": "#F4EEE1",            # page
    "parchment": "#FBF8F2",        # cards
    "white": "#FFFFFF",            # the chart canvas
    "ink": "#262A24",              # text
    "muted": "#6A6558",            # secondary text
    "success": "#4F7A4A",          # Moss
    "warning": "#B7791F",          # Ochre: icon and border
    "warning_text": "#8A5A12",     # Ochre: text
    "error": "#A63D2F",            # Brick
    "info": "#3E6B6B",             # Slate-teal
}

# Which token is the base of each Mantine colour. Shade 6 of every generated array is exactly that hex.
MANTINE_BASES = {
    "forest": "primary",
    "walnut": "secondary",
    "terracotta": "accent",
    "sage": "sage",
    "moss": "success",
    "ochre": "warning",
    "brick": "error",
    "slate": "info",
}
PRIMARY_NAME = "forest"
PRIMARY_SHADE = 6
# Mantine uses shade 7 for the hover of a filled button; the primary pins its hover and pressed colours to the tokens.
SHADE_OVERRIDES = {"forest": {7: "primary_hover", 8: "primary_pressed"}}


# ------------------------------------------------------------------------------------------------ colour maths
def _rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(c))) for c in rgb)


def mix(colour: str, other: str, amount: float) -> str:
    """`amount` of `other` blended into `colour`."""
    a, b = _rgb(colour), _rgb(other)
    return _hex(tuple(x + (y - x) * amount for x, y in zip(a, b)))


def _linear(value: int) -> float:
    v = value / 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(colour: str) -> float:
    r, g, b = (_linear(c) for c in _rgb(colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(foreground: str, background: str) -> float:
    """WCAG 2 contrast ratio."""
    hi, lo = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


_TINTS = [0.93, 0.85, 0.72, 0.56, 0.38, 0.18]   # shades 0-5: base blended into white
_SHADES = [0.15, 0.30, 0.45]                     # shades 7-9: base blended into black


def shades(base: str, overrides: dict[int, str] | None = None) -> list[str]:
    """Mantine's ten-shade array for one base colour; shade 6 is the base itself."""
    out = [mix(base, "#FFFFFF", t) for t in _TINTS] + [base.upper()] + [mix(base, "#000000", s) for s in _SHADES]
    for index, value in (overrides or {}).items():
        out[index] = value.upper()
    return out


def _legible(colour: str, background: str, ratio: float, ink: str) -> str:
    """The given colour, darkened toward Ink only as far as needed to reach `ratio` against the background."""
    amount = 0.0
    while contrast(mix(colour, ink, amount), background) < ratio and amount < 1:
        amount += 0.02
    return mix(colour, ink, amount)


def derive(c: dict[str, str]) -> dict[str, str]:
    """Tokens computed from the typed ones, never typed by hand."""
    return {
        "sage_soft": mix(c["sage"], c["parchment"], 0.8),        # selected rows, hover washes
        "sage_wash": mix(c["sage"], c["cream"], 0.82),           # very faint page tint
        "clay_wash": mix(c["accent"], c["cream"], 0.90),         # very faint page tint
        # input outlines need 3:1 on the card; Sand alone is too light
        "control_border": _legible(c["sand"], c["parchment"], 3.05, c["ink"]),
        "success_text": _legible(c["success"], c["parchment"], 4.5, c["ink"]),
        "info_text": _legible(c["info"], c["parchment"], 4.5, c["ink"]),
        "error_text": _legible(c["error"], c["parchment"], 4.5, c["ink"]),
        "accent_text": _legible(c["accent"], c["parchment"], 4.5, c["ink"]),
    }


def tokens(colours: dict[str, str] | None = None) -> dict[str, str]:
    colours = colours or COLOURS
    return {**colours, **derive(colours)}


TOKENS = tokens()

# ------------------------------------------------------------------------------------------------ type
# Apple devices have SF Pro natively (it can only be used as a system font and cannot be bundled); every other system falls
# through to the self-hosted Inter in assets/fonts, the closest freely licensed match.
FONT_STACK = '-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Inter", "Helvetica Neue", Helvetica, Arial, sans-serif'
FONT_MONO = 'ui-monospace, "SF Mono", Menlo, Consolas, monospace'  # only the JSON editor uses it

# (size in px, weight, letter-spacing in em, line-height). Weights stay in 400/500/600.
TYPE_SCALE = {
    "page_title": (30, 600, -0.022, 1.15),
    "section_title": (18, 600, -0.012, 1.3),
    "label": (14, 500, 0, 1.4),
    "body": (15, 400, 0, 1.55),
    "caption": (12.5, 400, 0.005, 1.45),
}

RADIUS = {"xs": "4px", "sm": "6px", "md": "10px", "lg": "16px", "xl": "999px"}  # xl is a full pill or circle (avatars)
SPACING = {"xs": "8px", "sm": "12px", "md": "16px", "lg": "24px", "xl": "32px"}
_SHADOW_RGB = "38, 42, 36"  # Ink, as r, g, b, for soft warm shadows
SHADOWS = {
    "xs": f"0 1px 2px rgba({_SHADOW_RGB}, 0.06)",
    "sm": f"0 1px 3px rgba({_SHADOW_RGB}, 0.07), 0 2px 8px rgba({_SHADOW_RGB}, 0.04)",
    "md": f"0 2px 6px rgba({_SHADOW_RGB}, 0.07), 0 8px 24px rgba({_SHADOW_RGB}, 0.06)",
    "lg": f"0 4px 10px rgba({_SHADOW_RGB}, 0.08), 0 16px 40px rgba({_SHADOW_RGB}, 0.08)",
    "xl": f"0 8px 16px rgba({_SHADOW_RGB}, 0.08), 0 24px 56px rgba({_SHADOW_RGB}, 0.10)",
}

# ------------------------------------------------------------------------------------------------ contrast rules
# (foreground token, background token, minimum ratio, what it is). Text needs 4.5, large text and component edges 3.
CONTRAST_RULES = [
    ("ink", "cream", 4.5, "body text on the page"),
    ("ink", "parchment", 4.5, "body text on a card"),
    ("ink", "white", 4.5, "chart text on the canvas"),
    ("ink", "sage_soft", 4.5, "text on a selected row"),
    ("ink", "sage", 4.5, "text on a sage fill"),
    ("muted", "cream", 4.5, "secondary text on the page"),
    ("muted", "parchment", 4.5, "secondary text on a card"),
    ("muted", "white", 4.5, "secondary text on white"),
    ("muted", "sage_soft", 4.5, "secondary text on a selected row"),
    ("white", "primary", 4.5, "button label on the primary"),
    ("white", "primary_hover", 4.5, "button label on primary hover"),
    ("white", "primary_pressed", 4.5, "button label on primary pressed"),
    ("white", "accent", 4.5, "label on a terracotta fill"),
    ("white", "secondary", 4.5, "label on a walnut fill"),
    ("primary", "parchment", 4.5, "links and active tab text on a card"),
    ("primary", "cream", 4.5, "links on the page"),
    ("secondary", "parchment", 4.5, "heading accents and icons on a card"),
    ("accent_text", "parchment", 4.5, "terracotta text on a card"),
    ("success_text", "parchment", 4.5, "success text"),
    ("warning_text", "parchment", 4.5, "warning text"),
    ("error_text", "parchment", 4.5, "error text"),
    ("info_text", "parchment", 4.5, "info text"),
    ("primary", "parchment", 3.0, "focus ring and component edges on a card"),
    ("primary", "cream", 3.0, "focus ring on the page"),
    ("control_border", "white", 3.0, "input outline on white"),
    ("control_border", "parchment", 3.0, "input outline on a card"),
    ("success", "parchment", 3.0, "success icon"),
    ("warning", "parchment", 3.0, "warning icon and border"),
    ("error", "parchment", 3.0, "error icon and border"),
    ("info", "parchment", 3.0, "info icon and border"),
    ("secondary", "cream", 3.0, "icons on the page"),
]


# ------------------------------------------------------------------------------------------------ generators
def mantine_colours(colours: dict[str, str] | None = None) -> dict[str, list[str]]:
    t = tokens(colours)
    return {name: shades(t[base], {i: t[key] for i, key in SHADE_OVERRIDES.get(name, {}).items()}) for name, base in MANTINE_BASES.items()}


def mantine_theme(colours: dict[str, str] | None = None) -> dict:
    t = tokens(colours)
    heading_sizes = {
        "h1": {"fontSize": f"{TYPE_SCALE['page_title'][0]}px", "fontWeight": str(TYPE_SCALE["page_title"][1]), "lineHeight": str(TYPE_SCALE["page_title"][3])},
        "h2": {"fontSize": f"{TYPE_SCALE['section_title'][0] + 4}px", "fontWeight": "600", "lineHeight": "1.25"},
        "h3": {"fontSize": f"{TYPE_SCALE['section_title'][0]}px", "fontWeight": str(TYPE_SCALE["section_title"][1]), "lineHeight": str(TYPE_SCALE["section_title"][3])},
        "h4": {"fontSize": f"{TYPE_SCALE['label'][0] + 1}px", "fontWeight": "600", "lineHeight": "1.35"},
        "h5": {"fontSize": f"{TYPE_SCALE['label'][0]}px", "fontWeight": "600", "lineHeight": "1.4"},
        "h6": {"fontSize": f"{TYPE_SCALE['caption'][0]}px", "fontWeight": "600", "lineHeight": "1.4"},
    }
    return {
        "primaryColor": PRIMARY_NAME,
        "primaryShade": PRIMARY_SHADE,
        "autoContrast": True,
        "luminanceThreshold": 0.3,
        "defaultRadius": "md",
        "fontFamily": FONT_STACK,
        "fontFamilyMonospace": FONT_MONO,
        "headings": {"fontFamily": FONT_STACK, "fontWeight": "600", "sizes": heading_sizes},
        "colors": mantine_colours(colours),
        "white": t["white"],
        "black": t["ink"],
        "radius": RADIUS,
        "spacing": SPACING,
        "shadows": SHADOWS,
        "focusRing": "auto",
        "cursorType": "pointer",
        "respectReducedMotion": True,
    }


def _css_name(name: str) -> str:
    return "--cb-" + name.replace("_", "-")


def css_root(colours: dict[str, str] | None = None) -> str:
    """`:root { ... }` with every token as a custom property, plus the Mantine variables that must follow the tokens."""
    lines = [f"  {_css_name(name)}: {value};" for name, value in tokens(colours).items()]
    lines.append(f"  --cb-font: {FONT_STACK};")
    lines.append(f"  --cb-font-mono: {FONT_MONO};")
    for name, (size, weight, spacing, line) in TYPE_SCALE.items():
        slug = name.replace("_", "-")
        lines += [f"  --cb-fs-{slug}: {size}px;", f"  --cb-fw-{slug}: {weight};", f"  --cb-ls-{slug}: {spacing}em;", f"  --cb-lh-{slug}: {line};"]
    lines += [f"  --cb-radius-{k}: {v};" for k, v in RADIUS.items()]
    lines += [f"  --cb-space-{k}: {v};" for k, v in SPACING.items()]
    lines += [f"  --cb-shadow-{k}: {v};" for k, v in SHADOWS.items()]
    root = ":root {\n" + "\n".join(lines) + "\n}"
    # Mantine writes these on html[data-mantine-color-scheme]; matching that selector (plus the element) outranks it
    mantine = {
        "--mantine-color-body": "var(--cb-parchment)",
        "--mantine-color-text": "var(--cb-ink)",
        "--mantine-color-dimmed": "var(--cb-muted)",
        "--mantine-color-default-border": "var(--cb-control-border)",
        "--mantine-color-default-hover": "var(--cb-sage-soft)",
        "--mantine-color-anchor": "var(--cb-primary)",
        "--mantine-color-placeholder": "var(--cb-muted)",
        "--mantine-color-error": "var(--cb-error-text)",
        "--mantine-font-family": "var(--cb-font)",
        "--mantine-font-family-headings": "var(--cb-font)",
        "--mantine-font-family-monospace": "var(--cb-font-mono)",
    }
    body = "\n".join(f"  {k}: {v};" for k, v in mantine.items())
    return f'{root}\nhtml:root[data-mantine-color-scheme="light"] {{\n{body}\n}}\n'




def manifest(name: str, icons: list[dict]) -> dict:
    return {
        "name": name, "short_name": name, "start_url": "/", "display": "standalone",
        "theme_color": COLOURS["primary"], "background_color": COLOURS["parchment"], "icons": icons,
    }
