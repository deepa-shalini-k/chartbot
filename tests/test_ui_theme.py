"""The UI design tokens: contrast, the generated Mantine and CSS output, and that no colour is written anywhere else."""
import re
from pathlib import Path

import pytest

from chartbot import ui_shell, ui_theme

ROOT = Path(__file__).resolve().parent.parent
RAW_HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")


@pytest.mark.parametrize("fg,bg,minimum,what", ui_theme.CONTRAST_RULES)
def test_contrast(fg, bg, minimum, what):
    ratio = ui_theme.contrast(ui_theme.TOKENS[fg], ui_theme.TOKENS[bg])
    assert ratio >= minimum, f"{what}: {fg} on {bg} is {ratio:.2f}:1, needs {minimum}:1"


def test_contrast_helper_matches_known_values():
    assert ui_theme.contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert ui_theme.contrast("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)


def test_mantine_arrays_have_ten_shades_and_shade_6_is_the_base():
    arrays = ui_theme.mantine_colours()
    assert set(arrays) == set(ui_theme.MANTINE_BASES)
    for name, key in ui_theme.MANTINE_BASES.items():
        assert len(arrays[name]) == 10
        assert arrays[name][6].upper() == ui_theme.TOKENS[key].upper()
        assert all(re.fullmatch(r"#[0-9A-F]{6}", shade) for shade in arrays[name])


def test_primary_shades_follow_the_hover_and_pressed_tokens():
    forest = ui_theme.mantine_colours()["forest"]
    assert forest[7] == ui_theme.COLOURS["primary_hover"] and forest[8] == ui_theme.COLOURS["primary_pressed"]


def test_mantine_theme_uses_the_tokens():
    theme = ui_theme.mantine_theme()
    assert theme["primaryColor"] == "forest" and theme["primaryShade"] == 6 and theme["autoContrast"] is True
    assert theme["fontFamily"] == ui_theme.FONT_STACK and theme["headings"]["fontFamily"] == ui_theme.FONT_STACK
    assert theme["defaultRadius"] == "md"
    assert theme["colors"]["forest"][theme["primaryShade"]] == ui_theme.COLOURS["primary"].upper()


def test_css_root_contains_every_token():
    css = ui_theme.css_root()
    assert css.lstrip().startswith(":root")
    for name, value in ui_theme.TOKENS.items():
        assert f"--cb-{name.replace('_', '-')}: {value};" in css
    assert ui_theme.FONT_STACK in css and ui_theme.FONT_MONO in css


def test_one_hex_edit_restyles_both_the_theme_and_the_css():
    edited = {**ui_theme.COLOURS, "primary": "#123456"}
    css, arrays, theme = ui_theme.css_root(edited), ui_theme.mantine_colours(edited), ui_theme.mantine_theme(edited)
    assert "--cb-primary: #123456;" in css and ui_theme.COLOURS["primary"] not in css
    assert arrays["forest"][6] == "#123456" and theme["colors"]["forest"][6] == "#123456"


def test_the_tokens_reach_the_page_head():
    page = ui_shell.index_string()
    assert ui_theme.css_root() in page
    assert f'content="{ui_theme.COLOURS["primary"]}"' in page  # theme-color
    for placeholder in ("{%app_entry%}", "{%config%}", "{%scripts%}", "{%renderer%}", "{%css%}", "{%metas%}", "{%title%}"):
        assert placeholder in page


def test_type_weights_stay_within_400_to_600():
    assert {weight for _, weight, _, _ in ui_theme.TYPE_SCALE.values()} <= {400, 500, 600}


def test_the_font_stack_starts_with_the_system_ui_font_and_ends_generic():
    assert ui_theme.FONT_STACK.startswith("-apple-system, BlinkMacSystemFont") and ui_theme.FONT_STACK.endswith("sans-serif")


@pytest.mark.parametrize("path", sorted((ROOT / "assets").glob("*.js")) + [ROOT / "assets" / "custom.css", ROOT / "app.py"], ids=lambda p: p.name)
def test_no_raw_colour_outside_ui_theme(path):
    assert not RAW_HEX.findall(path.read_text(encoding="utf-8")), f"{path.name} writes a hex colour; add a token to chartbot/ui_theme.py instead"


def test_no_rgb_or_hsl_literals_in_the_stylesheet():
    css = (ROOT / "assets" / "custom.css").read_text(encoding="utf-8")
    assert not re.search(r"\b(rgba?|hsla?)\(", css)


def test_the_stylesheet_does_not_request_third_party_fonts():
    css = (ROOT / "assets" / "custom.css").read_text(encoding="utf-8")
    assert "googleapis" not in css and "@import" not in css and "fonts/inter-latin-wght-normal.woff2" in css
    assert (ROOT / "assets" / "fonts" / "inter-latin-wght-normal.woff2").exists() and (ROOT / "assets" / "fonts" / "LICENSE.txt").exists()
