"""Regenerate the browser-tab, home-screen and social-card icons in assets/ from assets/brand/brain-circuit-square.svg.

Dev tool, not part of the app. Needs Pillow (requirements-dev.txt) and a Chromium-based browser (Edge, Chrome or Chromium) to
rasterise the SVG, since Pillow cannot read SVG. The logo is white line art, so every icon puts it, unmodified, on the primary
colour from chartbot/ui_theme.py.

    python scripts/make_icons.py            # uses the logo at assets/brand/brain-circuit-square.svg
    python scripts/make_icons.py my.svg     # swap the logo, then commit the regenerated assets/*.png and favicon.ico
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chartbot import ui_theme  # noqa: E402

LOGO = ROOT / "assets" / "brand" / "brain-circuit-square.svg"
OUT = ROOT / "assets"
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe", "msedge", "google-chrome", "chromium", "chromium-browser", "chrome",
]
SIZE = 1024


def find_browser() -> str:
    for candidate in BROWSERS:
        found = shutil.which(candidate) or (candidate if Path(candidate).exists() else None)
        if found:
            return found
    raise SystemExit("No Chromium-based browser found to rasterise the SVG.")


def rasterise(svg: Path) -> Image.Image:
    """The logo on the primary colour, SIZE x SIZE."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copy(svg, tmp / "logo.svg")
        (tmp / "page.html").write_text(
            f'<html><body style="margin:0;background:{ui_theme.COLOURS["primary"]}">'
            f'<img src="logo.svg" width="{SIZE}" height="{SIZE}" style="display:block"></body></html>', encoding="utf-8")
        shot = tmp / "shot.png"
        subprocess.run([find_browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--screenshot={shot}",
                        f"--window-size={SIZE},{SIZE}", (tmp / "page.html").as_uri()], check=True, capture_output=True)
        return Image.open(shot).convert("RGB").crop((0, 0, SIZE, SIZE))


def padded(base: Image.Image, size: int, scale: float) -> Image.Image:
    """The logo at `scale` of the tile, centred on the primary colour."""
    tile = Image.new("RGB", (size, size), ui_theme.COLOURS["primary"])
    inner = round(size * scale)
    tile.paste(base.resize((inner, inner), Image.LANCZOS), ((size - inner) // 2, (size - inner) // 2))
    return tile


def circular(image: Image.Image) -> Image.Image:
    mask = Image.new("L", (image.width * 4, image.height * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, mask.width - 1, mask.height - 1), fill=255)
    out = image.convert("RGBA")
    out.putalpha(mask.resize(image.size, Image.LANCZOS))
    return out


def main() -> None:
    svg = Path(sys.argv[1]) if len(sys.argv) > 1 else LOGO
    base = rasterise(svg)
    favicon_sizes = [16, 32, 48]
    circle = circular(base)
    circle.save(OUT / "favicon.ico", sizes=[(s, s) for s in favicon_sizes])
    circle.resize((32, 32), Image.LANCZOS).save(OUT / "favicon-32.png")
    padded(base, 180, 0.86).save(OUT / "apple-touch-icon.png")
    padded(base, 192, 0.8).save(OUT / "icon-192.png")
    padded(base, 512, 0.8).save(OUT / "icon-512.png")
    card = Image.new("RGB", (1200, 630), ui_theme.COLOURS["primary"])
    card.paste(base.resize((520, 520), Image.LANCZOS), (340, 55))
    card.save(OUT / "og-image.png")
    print("wrote favicon.ico, favicon-32.png, apple-touch-icon.png, icon-192.png, icon-512.png, og-image.png to", OUT)


if __name__ == "__main__":
    main()
