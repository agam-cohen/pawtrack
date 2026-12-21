"""Regenerate the PWA PNG icons in frontend/icons/ (requires Pillow).

    python scripts/generate_icons.py

The PNGs are committed, so this is only needed after changing the design.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ICONS = Path(__file__).resolve().parents[2] / "frontend" / "icons"
BG, PAW, MARK = (229, 240, 248), (127, 179, 213), (255, 255, 255)


def draw_icon(size: int, *, maskable: bool) -> Image.Image:
    scale = 4  # supersample for smooth edges
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if maskable:
        d.rectangle([0, 0, s, s], fill=BG)
        content = 0.62  # keep the paw inside the maskable safe zone
    else:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=BG)
        content = 0.82
    off = s * (1 - content) / 2
    u = s * content / 512  # design units are on a 512 grid

    def ellipse(cx, cy, rx, ry, fill=PAW):
        d.ellipse([off + (cx - rx) * u, off + (cy - ry) * u, off + (cx + rx) * u, off + (cy + ry) * u], fill=fill)

    ellipse(256, 326, 92, 78)
    for cx, cy in [(160, 228), (352, 228), (216, 160), (296, 160)]:
        ellipse(cx, cy, 36, 46)
    pts = [(222, 330), (246, 354), (292, 302)]
    d.line([(off + x * u, off + y * u) for x, y in pts], fill=MARK, width=int(22 * u), joint="curve")
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    ICONS.mkdir(parents=True, exist_ok=True)
    draw_icon(192, maskable=False).save(ICONS / "icon-192.png")
    draw_icon(512, maskable=False).save(ICONS / "icon-512.png")
    draw_icon(512, maskable=True).save(ICONS / "icon-maskable-512.png")
    draw_icon(180, maskable=True).convert("RGB").save(ICONS / "apple-touch-icon.png")
    print(f"icons written to {ICONS}")


if __name__ == "__main__":
    main()
