"""Render docs/assets/demo.gif: a terminal recording of the real `spendfuse simulate` output.

Usage: uv run --with pillow python scripts/make_demo_gif.py [out.gif]
The text comes from running the simulator, so the GIF never shows output the tool
doesn't produce. The only change: the lightning emoji becomes a drawn marker,
because monospace fonts have no glyph for it.
"""
from __future__ import annotations

import contextlib
import io
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from spendfuse import cli  # noqa: E402

BG = (17, 20, 28)
BAR = (35, 40, 54)
FG = (226, 230, 238)
MUTED = (140, 148, 166)
ORANGE = (255, 112, 41)
RED = (239, 68, 68)
GREEN = (52, 211, 153)
YELLOW = (250, 204, 21)
PAD, TITLE_H, LINE_H, SIZE = 22, 34, 22, 15
COMMAND = "spendfuse simulate"


def mono(size: int):
    for path in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Monaco.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def simulate_output() -> list:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.main(["simulate"])
    return buf.getvalue().rstrip("\n").split("\n")


def color_for(line: str):
    if "/hr  #" in line:
        n = line.count("#")
        return FG, (GREEN if n < 8 else YELLOW if n < 14 else RED)
    if line.startswith("Fuse tripped"):
        return RED, None
    if "SpendFuse tripped" in line:
        return ORANGE, None
    if "DRY-RUN" in line:
        return GREEN, None
    if line.startswith("_") or line.startswith("SpendFuse runaway"):
        return MUTED, None
    return FG, None


def frame(lines, typed, width, height, font, cursor=True):
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, TITLE_H], fill=BAR)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([16 + i * 22, 11, 28 + i * 22, 23], fill=c)
    d.text((width // 2, TITLE_H // 2), "spendfuse — offline demo, no AWS account needed",
           fill=MUTED, font=mono(13), anchor="mm")
    y = TITLE_H + PAD
    d.text((PAD, y), "$ ", fill=GREEN, font=font)
    d.text((PAD + font.getlength("$ "), y), typed, fill=FG, font=font)
    if cursor and not lines:
        x = PAD + font.getlength("$ " + typed)
        d.rectangle([x + 1, y + 2, x + 9, y + SIZE + 3], fill=FG)
    for line in lines:
        y += LINE_H
        fg, bar = color_for(line)
        x = PAD
        if line.startswith("⚡"):
            d.polygon([(x + 7, y + 1), (x + 1, y + 10), (x + 6, y + 10), (x + 3, y + 18),
                       (x + 11, y + 7), (x + 6, y + 7), (x + 9, y + 1)], fill=YELLOW)
            line = line[1:]
            x += 8
        if bar:
            head, hashes = line.split("  #", 1)[0] + "  ", "#" + line.split("  #", 1)[1]
            d.text((x, y), head, fill=fg, font=font)
            bx = x + font.getlength(head)
            d.rectangle([bx, y + 4, bx + font.getlength(hashes), y + SIZE + 1], fill=bar)
        else:
            d.text((x, y), line, fill=fg, font=font)
    return img


def main(out: str) -> None:
    font = mono(SIZE)
    lines = simulate_output()
    width = int(max(font.getlength(line) for line in lines) + 2 * PAD + 10)
    height = TITLE_H + 2 * PAD + LINE_H * (len(lines) + 1)
    frames, durations = [], []
    for i in range(len(COMMAND) + 1):  # typing
        frames.append(frame([], COMMAND[:i], width, height, font))
        durations.append(70 if i else 600)
    frames.append(frame([], COMMAND, width, height, font, cursor=False))
    durations.append(400)
    for i in range(1, len(lines) + 1):  # output appears line by line
        frames.append(frame(lines[:i], COMMAND, width, height, font))
        line = lines[i - 1]
        durations.append(650 if "/hr  #" in line else 900 if line.startswith("Fuse tripped") else 160)
    durations[-1] = 6000  # hold the result
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=64) for f in frames]
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=durations, loop=0,
                optimize=True, disposal=1)
    print(f"wrote {out} ({width}x{height}, {len(frames)} frames, {os.path.getsize(out) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "assets", "demo.gif"))
