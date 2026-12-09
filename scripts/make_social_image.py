"""Generate the 1280x640 social preview image (GitHub social preview + og:image).

Usage: python scripts/make_social_image.py [out.png]   (needs Pillow; uses macOS fonts,
falls back to Pillow's default font elsewhere). The chart is the real output of
`spendfuse simulate`, so the image never shows numbers the tool doesn't produce.
"""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from spendfuse import simulator  # noqa: E402

W, H = 1280, 640
BG = (17, 20, 28)
PANEL = (27, 32, 44)
FG = (240, 242, 247)
MUTED = (150, 158, 176)
ORANGE = (255, 112, 41)
RED = (239, 68, 68)
GREEN = (52, 211, 153)


def font(size: int, bold: bool = False):
    candidates = [("/System/Library/Fonts/HelveticaNeue.ttc", 1 if bold else 0),
                  ("/System/Library/Fonts/Helvetica.ttc", 1 if bold else 0)]
    for path, index in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size, index=index)
    return ImageFont.load_default(size=size)


def bolt(draw: ImageDraw.ImageDraw, x: int, y: int, s: float, color) -> None:
    pts = [(0.55, 0), (0.1, 0.56), (0.45, 0.56), (0.3, 1), (0.9, 0.38), (0.53, 0.38), (0.75, 0)]
    draw.polygon([(x + px * s, y + py * s) for px, py in pts], fill=color)


def main(out: str) -> None:
    sim = simulator.run()
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # left: brand + promise
    bolt(d, 72, 70, 78, ORANGE)
    d.text((168, 78), "SpendFuse", font=font(68, bold=True), fill=FG)
    d.text((72, 200), "The open-source kill switch", font=font(46, bold=True), fill=FG)
    d.text((72, 256), "for your AWS bill.", font=font(46, bold=True), fill=ORANGE)
    lines = ["Detects runaway spend in minutes, not hours.",
             "Throttles or stops the culprit. Never deletes.",
             "MCP budget check for AI agents."]
    for i, line in enumerate(lines):
        d.text((72, 350 + i * 42), "•  " + line, font=font(27), fill=MUTED)
    d.text((72, 560), "github.com/Clozq/spendfuse  ·  Apache-2.0", font=font(26, bold=True), fill=FG)

    # right: the real simulator chart
    px0, py0, px1, py1 = 760, 70, 1210, 570
    d.rounded_rectangle((px0, py0, px1, py1), radius=24, fill=PANEL)
    d.text((px0 + 28, py0 + 22), "$ spendfuse simulate", font=font(24, bold=True), fill=MUTED)
    d.text((px0 + 28, py0 + 56), "estimated spend, $/hour", font=font(19), fill=MUTED)
    points = sim.timeline
    peak = max(p["usd_per_hour"] for p in points)
    base_y, top_y = py1 - 120, py0 + 110
    bar_w, gap = 56, 22
    for i, p in enumerate(points):
        h = (base_y - top_y) * p["usd_per_hour"] / peak
        x = px0 + 40 + i * (bar_w + gap)
        tripped = i == len(points) - 1
        d.rounded_rectangle((x, base_y - h, x + bar_w, base_y), radius=8,
                            fill=RED if tripped else ORANGE)
        d.text((x + 4, base_y + 10), f"+{int(p['minute'])}m", font=font(20), fill=MUTED)
        d.text((x - 2, base_y - h - 30), f"${p['usd_per_hour']:.1f}", font=font(19, bold=True), fill=FG)
    bolt(d, px0 + 26, py1 - 70, 30, GREEN)
    d.text((px0 + 60, py1 - 70), f"Fuse tripped at +{sim.detected_minute} min",
           font=font(27, bold=True), fill=GREEN)
    d.text((px0 + 28, py1 - 36), "runaway Lambda throttled · simulated", font=font(20), fill=MUTED)

    img.save(out, optimize=True)
    print(f"wrote {out} ({W}x{H})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join("docs", "assets", "social.png"))
