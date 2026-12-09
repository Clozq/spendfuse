"""Build docs/llms-full.txt: every docs page, in nav order, as clean markdown.

AI crawlers can ingest the whole documentation in one fetch. Front matter
and embedded <script> blocks (JSON-LD) are stripped; each page is prefixed
with its canonical URL. tests/test_seo.py fails if the file is stale.

Usage: python scripts/build_llms_full.py
"""
from __future__ import annotations

import os
import re

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(ROOT, "docs")


def nav_pages(nav) -> list:
    pages = []
    for item in nav:
        for value in item.values():
            pages.extend(nav_pages(value) if isinstance(value, list) else [value])
    return pages


def page_url(site: str, page: str) -> str:
    slug = page[:-3]
    return site if slug == "index" else f"{site}{slug}/"


def render() -> str:
    with open(os.path.join(ROOT, "mkdocs.yml"), encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    site = cfg["site_url"]
    parts = [
        "# SpendFuse — full documentation",
        "",
        f"> {' '.join(cfg['site_description'].split())}",
        "",
        f"Source: {site} · Repository: {cfg['repo_url']} · License: Apache-2.0",
    ]
    for page in nav_pages(cfg["nav"]):
        with open(os.path.join(DOCS, page), encoding="utf-8") as fh:
            text = fh.read()
        text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
        text = re.sub(r"<script.*?</script>\s*", "", text, flags=re.S)
        parts += ["", "---", "", f"URL: {page_url(site, page)}", "", text.strip()]
    return "\n".join(parts) + "\n"


def main() -> None:
    out = os.path.join(DOCS, "llms-full.txt")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(render())
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
