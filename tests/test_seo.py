"""Keeps the launch SEO/GEO artifacts honest: valid llms.txt, no dead links,
one consistent definition sentence everywhere, search-friendly metadata."""
import json
import os
import re

import pytest
import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(ROOT, "docs")
SITE = "https://clozq.github.io/spendfuse/"
DEFINITION = ("SpendFuse is an open-source AWS spending kill switch")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def front_matter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return yaml.safe_load(m.group(1)) if m else {}


DOC_PAGES = sorted(f for f in os.listdir(DOCS) if f.endswith(".md"))


# ---------------------------------------------------------------- llms.txt

def llms_entries(text):
    return re.findall(r"^- \[([^\]]+)\]\(([^)]+)\): (.+)$", text, re.M)


def test_llms_txt_copies_are_identical():
    assert read("llms.txt") == read("docs", "llms.txt")


def test_llms_txt_format():
    text = read("llms.txt")
    lines = text.splitlines()
    assert lines[0].startswith("# ") and lines[0] == "# SpendFuse"
    quote = next(line for line in lines if line.startswith("> "))
    assert len(quote) - 2 < 200
    for section in ("## Docs", "## Key Facts", "## Contact"):
        assert section in lines, section
    entries = llms_entries(text)
    assert 10 <= len(entries) <= 30
    for title, url, desc in entries:
        assert url.startswith("https://"), url
        assert 10 <= len(desc.split()) <= 30, (title, len(desc.split()))
    assert 30 <= len(lines) <= 200


def test_llms_txt_docs_links_point_at_real_pages():
    for _, url, _ in llms_entries(read("llms.txt")):
        if not url.startswith(SITE):
            continue
        slug = url[len(SITE):].strip("/")
        if slug.endswith(".txt"):
            assert os.path.exists(os.path.join(DOCS, slug)), f"llms.txt links to missing file: {url}"
            continue
        page = "index.md" if slug == "" else f"{slug}.md"
        assert page in DOC_PAGES, f"llms.txt links to missing page: {url}"


def test_llms_txt_lists_every_docs_page():
    urls = {url for _, url, _ in llms_entries(read("llms.txt"))}
    for page in DOC_PAGES:
        slug = page[:-3]
        url = SITE if slug == "index" else f"{SITE}{slug}/"
        assert url in urls, f"llms.txt is missing {url}"


def test_llms_full_txt_is_fresh():
    import runpy
    build = runpy.run_path(os.path.join(ROOT, "scripts", "build_llms_full.py"))
    assert read("docs", "llms-full.txt") == build["render"](), \
        "stale: run python scripts/build_llms_full.py"
    assert "<script" not in read("docs", "llms-full.txt")


# ---------------------------------------------------------------- docs site

def test_every_doc_page_has_title_and_snippet_length_description():
    for page in DOC_PAGES:
        meta = front_matter(read("docs", page))
        assert meta.get("title"), page
        desc = meta.get("description", "")
        assert 70 <= len(desc) <= 200, (page, len(desc))


def test_titles_fit_in_search_results():
    """Google truncates titles around 60 characters; keep the query-matching part visible."""
    for page in DOC_PAGES:
        title = front_matter(read("docs", page))["title"]
        assert len(title) <= 60, (page, len(title))


def test_nav_covers_every_page_and_nothing_missing():
    cfg = yaml.safe_load(read("mkdocs.yml").replace("!!python", ""))

    def walk(items):
        for item in items:
            for value in item.values():
                if isinstance(value, list):
                    yield from walk(value)
                else:
                    yield value
    nav = set(walk(cfg["nav"]))
    assert nav == set(DOC_PAGES)


def test_every_page_answers_first():
    """The first paragraph after the H1 is bold (the answer) and names SpendFuse."""
    for page in DOC_PAGES:
        body = re.sub(r"^---\n.*?\n---\n", "", read("docs", page), flags=re.S).strip()
        paragraphs = [p for p in body.split("\n\n") if p.strip()]
        assert paragraphs[0].startswith("# "), page
        assert paragraphs[1].startswith("**"), f"{page}: lead with a bold direct answer"
        assert "SpendFuse" in paragraphs[1], page


@pytest.mark.parametrize("doc", ["README.md"] + [f"docs/{p}" for p in DOC_PAGES])
def test_no_dead_relative_links(doc):
    text = read(doc)
    base = os.path.dirname(os.path.join(ROOT, doc))
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
        if re.match(r"^(https?:|mailto:|\.\./\.\./issues)", target):
            continue
        assert os.path.exists(os.path.join(base, target)), f"{doc}: dead link {target}"


def test_robots_welcomes_ai_crawlers():
    text = read("docs", "robots.txt")
    for bot in ("GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended"):
        assert f"User-agent: {bot}\nAllow: /" in text, bot
    assert "Disallow: /\n" not in text
    assert f"Sitemap: {SITE}sitemap.xml" in text


FAQ_PAGES = [p for p in DOC_PAGES if '"FAQPage"' in read("docs", p)]


def test_faq_page_and_guides_carry_faq_markup():
    assert "faq.md" in FAQ_PAGES and len(FAQ_PAGES) >= 2


@pytest.mark.parametrize("page", FAQ_PAGES)
def test_faq_jsonld_matches_visible_answers(page):
    """Structured data must mirror visible content (search engines penalize mismatch)."""
    text = read("docs", page)
    data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>',
                                text, re.S).group(1))
    assert data["@type"] == "FAQPage"
    visible = text.replace("`", "")
    for q in data["mainEntity"]:
        assert re.search(rf"^#{{2,3}} {re.escape(q['name'])}$", text, re.M), q["name"]
        assert q["acceptedAnswer"]["text"] in visible, q["name"]


def test_every_page_has_a_freshness_date():
    import datetime as dt
    for page in DOC_PAGES:
        updated = front_matter(read("docs", page)).get("updated")
        assert isinstance(updated, dt.date), f"{page}: add 'updated: YYYY-MM-DD' to front matter"


def test_social_preview_image_is_1280x640_png():
    with open(os.path.join(DOCS, "assets", "social.png"), "rb") as fh:
        head = fh.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    assert (width, height) == (1280, 640)


def test_social_and_article_tags_in_theme():
    html = read("overrides", "main.html")
    for tag in ('property="og:title"', 'property="og:description"', 'property="og:image"',
                'property="og:url"', 'name="twitter:card"', '"TechArticle"', '"dateModified"'):
        assert tag in html, tag
    assert 'assets/social.png' in html


def test_software_jsonld_is_valid_json():
    html = read("overrides", "main.html")
    blob = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
    data = json.loads(blob)
    assert data["@type"] == "SoftwareApplication" and data["offers"]["price"] == "0"


# ---------------------------------------------------------------- entity consistency

def test_definition_sentence_is_identical_everywhere():
    sources = {
        "README.md": read("README.md"),
        "docs/index.md": read("docs", "index.md"),
        "docs/faq.md": read("docs", "faq.md"),
        "llms.txt": read("llms.txt"),
        "CITATION.cff": " ".join(read("CITATION.cff").split()),
        "mkdocs.yml": " ".join(read("mkdocs.yml").split()),
        "overrides/main.html": read("overrides", "main.html"),
    }
    for name, text in sources.items():
        assert DEFINITION in text, f"{name} lacks the canonical definition sentence"


def test_versions_agree():
    from spendfuse import __version__
    assert f'version = "{__version__}"' in read("pyproject.toml")
    assert f"version: {__version__}" in read("CITATION.cff")
    assert f'"softwareVersion": "{__version__}"' in read("overrides", "main.html")


def test_mcp_registry_server_json():
    from spendfuse import __version__, cli
    srv = json.loads(read("server.json"))
    assert srv["$schema"].endswith("/server.schema.json")
    assert re.fullmatch(r"[a-zA-Z0-9.-]+/[a-zA-Z0-9._-]+", srv["name"])
    assert len(srv["description"]) <= 100
    assert srv["version"] == __version__
    [pkg] = srv["packages"]
    assert pkg["registryType"] == "pypi" and pkg["identifier"] == "spendfuse"
    assert pkg["version"] == __version__ and pkg["transport"] == {"type": "stdio"}
    # PyPI ownership marker must match the server name exactly
    assert f"<!-- mcp-name: {srv['name']} -->" in read("README.md")
    # the declared arguments are ones the real CLI accepts
    args = [a["value"] if a["type"] == "positional" else a["name"] for a in pkg["packageArguments"]]
    assert args[0] == "mcp"
    src = read("spendfuse", "cli.py")
    for flag in args[1:]:
        assert f'"{flag}"' in src, flag
    assert cli.main  # entry point that uvx runs


def test_boto3_is_a_core_dependency():
    """uvx installs only core deps; the MCP server needs boto3 for --status-table."""
    deps = re.search(r"^dependencies = \[(.*?)\]", read("pyproject.toml"), re.M).group(1)
    assert "boto3" in deps


def test_github_metadata_limits():
    script = read("scripts", "set_github_metadata.sh")
    topics = re.search(r"TOPICS=\((.*?)\)", script, re.S).group(1).split()
    assert len(topics) <= 20 and len(set(topics)) == len(topics)
    assert all(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", t) for t in topics)
    desc = re.search(r'DESCRIPTION="([^"]+)"', script).group(1)
    assert len(desc) <= 350
