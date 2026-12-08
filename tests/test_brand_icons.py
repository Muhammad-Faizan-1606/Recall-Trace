"""The RecallTrace icon sprite and status glyphs are well-formed, and every icon a
template asks for exists (a broken sprite blanks every icon at once)."""

import re
from pathlib import Path
from xml.dom import minidom

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"
TEMPLATES = STATIC.parent / "templates"


def sprite_ids():
    document = minidom.parse(str(STATIC / "brand" / "icons.svg"))
    return {s.getAttribute("id")[2:] for s in document.getElementsByTagName("symbol")}


def test_every_requested_icon_exists():
    ids = sprite_ids()
    wanted = set()
    for template in TEMPLATES.rglob("*.html"):
        text = template.read_text()
        wanted |= set(re.findall(r"icon\('([a-z0-9-]+)'\)", text))
        wanted |= set(re.findall(r"nav_link\(url_for\([^)]*\), '[^']+', '([a-z0-9-]+)'", text))
    assert wanted and wanted <= ids, sorted(wanted - ids)


def test_icon_lines_and_trace_nodes_are_separated():
    for symbol in minidom.parse(str(STATIC / "brand" / "icons.svg")).getElementsByTagName("symbol"):
        groups = symbol.getElementsByTagName("g")
        assert groups and groups[0].getAttribute("fill") == "none", symbol.getAttribute("id")
        for node in symbol.childNodes:
            if node.nodeType == node.ELEMENT_NODE and node.tagName != "g":
                assert node.getAttribute("stroke") == "none", symbol.getAttribute("id")


def test_glyphs_parse_and_the_stylesheet_points_at_them():
    css = (STATIC / "app.css").read_text()
    for name in re.findall(r"brand/glyphs/([a-z-]+\.svg)", css):
        minidom.parse(str(STATIC / "brand" / "glyphs" / name))
    assert "vendor/icons" not in css
