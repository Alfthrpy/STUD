"""
PDF export for a course result: same content as the interactive HTML viewer
(exporter.py) — concept graph, every slide of every deck, glossary — but laid
out as a single linear document (no carousel/click-to-reveal) and rendered to
PDF via headless Chromium (Playwright) so internal `#anchor` links stay
clickable and Mermaid/Vis.js diagrams render as static content.
"""

from __future__ import annotations

import html
import json
import re
import sys
import urllib.request
from pathlib import Path

from stud_flow import exporter

_MERMAID_CDN_URL = "https://unpkg.com/mermaid@11/dist/mermaid.min.js"
_MERMAID_CACHE = Path("output/_mermaidjs_cache.js")

_GW_ID = "__course_gateway__"

# Light-theme node colors (the interactive viewer uses a dark palette; a PDF
# report reads better on a light page — see plan's "better-ui" polish notes).
_CORE_BG = "rgba(79,70,229,0.85)"
_CORE_BD = "rgba(67,56,202,0.9)"
_EXT_BG = "rgba(226,232,240,0.9)"
_EXT_BD = "rgba(148,163,184,0.7)"
_GW_BG = "rgba(217,119,6,0.9)"
_GW_BD = "rgba(180,83,9,1)"


def _fetch_mermaidjs() -> str:
    if _MERMAID_CACHE.exists() and _MERMAID_CACHE.stat().st_size > 10_000:
        print("  Using cached Mermaid.js ...")
        content = _MERMAID_CACHE.read_text(encoding="utf-8")
    else:
        print("  Downloading Mermaid.js (first time only) ...")
        with urllib.request.urlopen(_MERMAID_CDN_URL, timeout=30) as resp:
            content = resp.read().decode("utf-8")
        _MERMAID_CACHE.parent.mkdir(parents=True, exist_ok=True)
        _MERMAID_CACHE.write_text(content, encoding="utf-8")
        print("  Cached to", _MERMAID_CACHE)
    return content.replace("</script>", "<\\/script>")


def _esc(text: str) -> str:
    return html.escape(text or "", quote=False)


def _wrap_label(label: str) -> str:
    """Mirror interactive_viewer.html's wrapLabel(): break into <=3 lines, ~18 chars each."""
    words = (label or "").split()
    lines: list[str] = []
    line = ""
    for word in words:
        nxt = f"{line} {word}".strip()
        if len(nxt) > 18 and line:
            lines.append(line)
            line = word
        else:
            line = nxt
    if line:
        lines.append(line)
    return "\n".join(lines[:3])


def _compute_levels(concepts: list[dict]) -> dict[str, int]:
    """Depth of each concept from the nearest root (a concept with no deps), 1-based."""
    by_id = {c["id"]: c for c in concepts}
    levels: dict[str, int] = {}

    def level_of(cid: str, seen: frozenset[str]) -> int:
        if cid in levels:
            return levels[cid]
        if cid in seen:
            return 1  # cycle guard
        concept = by_id.get(cid)
        deps = [d for d in (concept.get("depends_on") or []) if d in by_id] if concept else []
        levels[cid] = 1 if not deps else 1 + max(level_of(d, seen | {cid}) for d in deps)
        return levels[cid]

    for c in concepts:
        level_of(c["id"], frozenset())
    return levels


# Target vertical budget the graph should stabilize into (a bit under the
# #network-container CSS height, leaving room for its border/padding) — used
# to derive spacing so vis.js's fit() never has to shrink the *whole* graph
# down just because one level happens to have many sibling nodes.
_GRAPH_HEIGHT_BUDGET_PX = 560
_NODE_BOX_H_PX = 52
# Node centers must stay at least one box-height apart in layout coordinates,
# or boxes physically overlap — fit() only rescales the camera zoom, it
# doesn't re-flow positions, so a spacing floor below the box height overlaps
# at every zoom level, not just when the budget is exceeded.
_MIN_NODE_SPACING = _NODE_BOX_H_PX + 8
_MAX_NODE_SPACING = 170
_MIN_LEVEL_SEPARATION = 170
_MAX_LEVEL_SEPARATION = 260


def _compute_graph_spacing(levels: dict[str, int]) -> tuple[int, int]:
    """Derive (nodeSpacing, levelSeparation) from the concept levels so the
    busiest level's column of nodes fits the height budget without an
    excessive uniform fit()-driven shrink of the whole graph."""
    counts: dict[int, int] = {}
    for lvl in levels.values():
        counts[lvl] = counts.get(lvl, 0) + 1
    max_per_level = max(counts.values()) if counts else 1

    if max_per_level <= 1:
        node_spacing = _MAX_NODE_SPACING
    else:
        available = _GRAPH_HEIGHT_BUDGET_PX - max_per_level * _NODE_BOX_H_PX
        node_spacing = available / (max_per_level - 1)
        node_spacing = max(_MIN_NODE_SPACING, min(_MAX_NODE_SPACING, node_spacing))

    n_levels = (max(levels.values()) if levels else 0) + 1  # +1 for the gateway level 0
    if n_levels <= 5:
        level_separation = _MAX_LEVEL_SEPARATION
    else:
        level_separation = max(_MIN_LEVEL_SEPARATION, _MAX_LEVEL_SEPARATION - (n_levels - 5) * 15)

    return round(node_spacing), round(level_separation)


def _build_graph_data(concepts: list[dict], course_name: str) -> str:
    """Build {nodes, edges} for a static Vis.js network, mirroring the node/edge
    styling in interactive_viewer.html but with a light-theme palette and every
    dependency edge shown (no click-to-reveal gating — the print doc can't react
    to clicks, so the full graph is shown immediately)."""
    by_id = {c["id"]: c for c in concepts}
    levels = _compute_levels(concepts)
    node_spacing, level_separation = _compute_graph_spacing(levels)

    nodes = [{
        "id": _GW_ID,
        "label": _wrap_label(course_name),
        "level": 0,
        "shape": "box",
        "color": {"background": _GW_BG, "border": _GW_BD},
        "font": {"color": "#fff", "size": 15, "bold": True, "face": "Segoe UI, system-ui, sans-serif"},
        "borderWidth": 2,
        "margin": {"top": 10, "bottom": 10, "left": 16, "right": 16},
        "widthConstraint": {"maximum": 170},
    }]
    for c in concepts:
        is_core = bool(c.get("is_core"))
        nodes.append({
            "id": c["id"],
            "label": _wrap_label(c["name"]),
            "level": levels.get(c["id"], 1),
            "shape": "box",
            "color": {
                "background": _CORE_BG if is_core else _EXT_BG,
                "border": _CORE_BD if is_core else _EXT_BD,
            },
            "font": {
                "color": "#fff" if is_core else "#1e293b",
                "size": 14 if is_core else 12,
                "bold": is_core,
                "face": "Segoe UI, system-ui, sans-serif",
            },
            "borderWidth": 2 if is_core else 1,
            "margin": {"top": 10, "bottom": 10, "left": 16, "right": 16},
            "widthConstraint": {"maximum": 170 if is_core else 155},
        })

    # Edges converging on the same node get a different curvature each (round-robin
    # through a small set of roundness values) so they fan out instead of stacking
    # into one blurred band — the main source of "burik" clutter in dense graphs.
    _ROUNDNESS_STEPS = [0.2, 0.32, 0.44, 0.56]
    incoming_count: dict[str, int] = {}

    def _next_roundness(to_id: str) -> float:
        n = incoming_count.get(to_id, 0)
        incoming_count[to_id] = n + 1
        return _ROUNDNESS_STEPS[n % len(_ROUNDNESS_STEPS)]

    edges = []
    root_concepts = [c for c in concepts if not c.get("depends_on")]
    for c in root_concepts:
        edges.append({
            "id": f"{_GW_ID}->{c['id']}", "from": _GW_ID, "to": c["id"],
            "arrows": {"to": {"enabled": True, "scaleFactor": 0.6, "type": "arrow"}},
            "color": {"color": "rgba(217,119,6,0.45)"},
            "dashes": [8, 5],
            "smooth": {"type": "cubicBezier", "forceDirection": "horizontal", "roundness": _next_roundness(c["id"])},
            "width": 1.6,
        })
    for c in concepts:
        for dep_id in c.get("depends_on") or []:
            if dep_id not in by_id or dep_id == c["id"]:
                continue
            edges.append({
                "id": f"{dep_id}->{c['id']}", "from": dep_id, "to": c["id"],
                "arrows": {"to": {"enabled": True, "scaleFactor": 0.5, "type": "arrow"}},
                "color": {"color": "rgba(79,70,229,0.32)" if c.get("is_core") else "rgba(100,116,139,0.28)"},
                "smooth": {"type": "cubicBezier", "forceDirection": "horizontal", "roundness": _next_roundness(c["id"])},
                "width": 1.2 if c.get("is_core") else 0.9,
            })

    layout = {"nodeSpacing": node_spacing, "levelSeparation": level_separation}
    return json.dumps(
        {"nodes": nodes, "edges": edges, "layout": layout}, ensure_ascii=False
    ).replace("</", "<\\/")


def _build_toc(concepts: list[dict], has_glossary: bool) -> str:
    items = "".join(f'<li><a href="#concept-{c["id"]}">{_esc(c["name"])}</a></li>' for c in concepts)
    glossary_item = '<div class="toc-glossary"><a href="#glossary">Glosarium</a></div>' if has_glossary else ""
    return f'<section id="toc"><h2>Daftar Isi</h2><ol>{items}</ol>{glossary_item}</section>'


def _build_slide_block(slide: dict) -> str:
    has_mermaid = bool((slide.get("mermaid_diagram") or "").strip())
    has_illustration = (not has_mermaid) and bool(slide.get("illustration_url"))

    parts = ['<div class="slide-block">']
    if slide.get("title"):
        parts.append(f'<div class="slide-title">{slide["title"]}</div>')
    if slide.get("explanation"):
        parts.append(f'<div class="article-para">{slide["explanation"]}</div>')
    if slide.get("body"):
        bullets = "".join(f"<li>{b}</li>" for b in slide["body"])
        parts.append(f'<ul class="article-bullets">{bullets}</ul>')
    if slide.get("example"):
        parts.append(f'<div class="example-card"><p>{slide["example"]}</p></div>')

    if has_mermaid:
        dsl = html.escape(slide["mermaid_diagram"], quote=True)
        parts.append(f'<pre class="mermaid">{dsl}</pre>')
        if slide.get("mermaid_caption"):
            parts.append(f'<div class="mermaid-caption">{_esc(slide["mermaid_caption"])}</div>')
    elif has_illustration:
        parts.append(f'<img class="slide-img" src="{_esc(slide["illustration_url"])}" />')
        caption = _esc(slide.get("illustration_caption") or "")
        attribution = _esc(slide.get("illustration_attribution") or "")
        if caption or attribution:
            parts.append(f'<div class="slide-img-caption">{caption} {attribution}</div>')

    parts.append("</div>")
    return "".join(parts)


def _build_deck_slides_html(deck: dict | None) -> str:
    if not deck or not deck.get("slides"):
        return ""
    return "".join(_build_slide_block(s) for s in deck["slides"])


def _build_gateway_section(gateway_deck: dict | None, course_name: str) -> str:
    if not gateway_deck:
        return ""
    return (
        '<section class="gateway" id="concept-gateway">'
        f"<h2>{_esc(course_name)} — Pengantar</h2>"
        f"{_build_deck_slides_html(gateway_deck)}"
        "</section>"
    )


def _build_concept_section(concept: dict, deck: dict | None) -> str:
    badge_cls = "core" if concept.get("is_core") else "ext"
    badge_label = "Core Concept" if concept.get("is_core") else "Extended"

    parts = [f'<section class="concept" id="concept-{concept["id"]}">']
    parts.append(f'<div class="badge {badge_cls}">{badge_label}</div>')
    parts.append(f'<h2>{_esc(concept["name"])}</h2>')
    if concept.get("core_truth"):
        parts.append(f'<div class="core-truth">{_esc(concept["core_truth"])}</div>')

    why, opp, disaster = concept.get("why"), concept.get("opportunities"), concept.get("disasters")
    if why or opp or disaster:
        parts.append('<dl class="context-list">')
        if why:
            parts.append(f'<div class="context-row"><dt>Mengapa Penting</dt><dd>{why}</dd></div>')
        if opp:
            parts.append(f'<div class="context-row"><dt>Peluang</dt><dd>{opp}</dd></div>')
        if disaster:
            parts.append(f'<div class="context-row"><dt>Risiko Jika Diabaikan</dt><dd>{disaster}</dd></div>')
        parts.append("</dl>")

    parts.append(_build_deck_slides_html(deck))
    parts.append("</section>")
    return "".join(parts)


def _build_glossary_section(glossary_entries: list[dict]) -> str:
    if not glossary_entries:
        return ""
    sorted_entries = sorted(glossary_entries, key=lambda e: e["term"].lower())
    rows = "".join(
        f'<dt id="glossary-{exporter._slugify(e["term"])}">{_esc(e["term"])}</dt>'
        f'<dd>{_esc(e["definition"])}</dd>'
        for e in sorted_entries
    )
    return f'<section id="glossary"><h2>Glosarium</h2><dl>{rows}</dl></section>'


def _build_print_html(
    *,
    course_name: str,
    course_description: str,
    toc_html: str,
    gateway_html: str,
    concept_sections_html: str,
    glossary_html: str,
    graph_data_json: str,
    visjs_src: str,
    mermaidjs_src: str,
) -> str:
    template_path = Path(__file__).parent / "templates" / "print_report.html"
    template = template_path.read_text(encoding="utf-8")

    substitutions = {
        "course_name": _esc(course_name),
        "course_description": _esc(course_description),
        "toc_html": toc_html,
        "gateway_html": gateway_html,
        "concept_sections_html": concept_sections_html,
        "glossary_html": glossary_html,
        "graph_data_json": graph_data_json,
        "visjs_src": visjs_src,
        "mermaidjs_src": mermaidjs_src,
    }
    for key, value in substitutions.items():
        template = re.sub(r"\{\s*" + key + r"\s*\}", lambda _, v=value: v, template)
    return template


_PAGE_WIDTH_MM = 297  # A4 landscape
_MARGIN_TOP_MM = 14
_MARGIN_BOTTOM_MM = 14
_MARGIN_LEFT_MM = 16
_MARGIN_RIGHT_MM = 16


def _mm_to_px(mm: float) -> int:
    return round(mm * 96 / 25.4)


def _render_pdf(html_content: str, output_pdf_path: Path) -> None:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run `uv add playwright` (or `uv sync` if "
            "already declared) then `uv run playwright install chromium`."
        ) from exc

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except PlaywrightError as exc:
            raise RuntimeError(
                "Chromium not found for Playwright. Run: `uv run playwright install chromium`"
            ) from exc

        try:
            # The vis.js graph draws onto a <canvas> whose backing-store size is
            # fixed in pixels when the network is created. Match the viewport
            # width to the PDF's printable content width (page minus margins) so
            # that size is correct up front — Chromium's print pass doesn't
            # re-trigger canvas-sizing JS, so a mismatch here leaves the graph
            # rendered small and left-aligned inside a wider printed container.
            # device_scale_factor=2 renders canvas content (the vis.js graph) at
            # 2x pixel density before Chromium rasterizes it into the PDF —
            # without it the graph looks noticeably blurry next to the crisp
            # vector text/SVG around it.
            content_width_px = _mm_to_px(_PAGE_WIDTH_MM - _MARGIN_LEFT_MM - _MARGIN_RIGHT_MM)
            page = browser.new_page(
                viewport={"width": content_width_px, "height": 1000},
                device_scale_factor=2,
            )
            page.set_content(html_content, wait_until="load")
            try:
                page.wait_for_function("window.__pdfReady === true", timeout=20_000)
            except PlaywrightTimeoutError:
                print("  [WARN] PDF readiness flag timed out after 20s — printing current state anyway.")
            page.wait_for_timeout(300)  # let mermaid's post-promise layout pass settle
            page.pdf(
                path=str(output_pdf_path),
                format="A4",
                landscape=True,
                print_background=True,
                margin={
                    "top": f"{_MARGIN_TOP_MM}mm",
                    "bottom": f"{_MARGIN_BOTTOM_MM}mm",
                    "left": f"{_MARGIN_LEFT_MM}mm",
                    "right": f"{_MARGIN_RIGHT_MM}mm",
                },
                display_header_footer=False,
            )
        finally:
            browser.close()


def generate_pdf(result_json_path: str, output_pdf_path: str) -> None:
    result_json_path = Path(result_json_path)
    output_pdf_path = Path(output_pdf_path)

    with open(result_json_path, encoding="utf-8") as f:
        data = json.load(f)

    all_concepts = data["concept_tree"]["verified_concept_tree"]
    glossary_entries = data.get("glossary", {}).get("entries", [])

    def concept_link(cid: str, name: str) -> str:
        return f'<a class="concept-link" href="#concept-{cid}">{name}</a>'

    def glossary_link(term: str, definition: str) -> str:
        return f'<a class="glossary-ref" href="#glossary-{exporter._slugify(term)}">\\1</a>'

    slide_decks = exporter._linkify_slides(data["slide_decks"], all_concepts, link_builder=concept_link)
    slide_decks, gateway_deck = exporter._glossarify_slides(
        slide_decks,
        glossary_entries,
        gateway_deck=data.get("gateway_deck"),
        link_builder=glossary_link,
    )

    deck_by_concept_id = {d["concept_id"]: d for d in slide_decks}

    def find_deck(concept: dict) -> dict | None:
        return deck_by_concept_id.get(concept["id"]) or deck_by_concept_id.get(
            exporter._slugify(concept["name"])
        )

    visjs_src = exporter._fetch_visjs()
    mermaidjs_src = _fetch_mermaidjs()

    toc_html = _build_toc(all_concepts, bool(glossary_entries))
    graph_data_json = _build_graph_data(all_concepts, data["course_name"])
    gateway_html = _build_gateway_section(gateway_deck, data["course_name"])
    concept_sections_html = "".join(
        _build_concept_section(c, find_deck(c)) for c in all_concepts
    )
    glossary_html = _build_glossary_section(glossary_entries)

    html_content = _build_print_html(
        course_name=data["course_name"],
        course_description=data.get("course_description", ""),
        toc_html=toc_html,
        gateway_html=gateway_html,
        concept_sections_html=concept_sections_html,
        glossary_html=glossary_html,
        graph_data_json=graph_data_json,
        visjs_src=visjs_src,
        mermaidjs_src=mermaidjs_src,
    )

    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    _render_pdf(html_content, output_pdf_path)

    print(f"  [OK] PDF generated -> {output_pdf_path}")
    if glossary_entries:
        print(f"  [OK] Glossary: {len(glossary_entries)} terms listed")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python -m stud_flow.pdf_exporter <result_json_path> [output_pdf_path]")
        sys.exit(1)

    src = sys.argv[1]
    dest = sys.argv[2] if len(sys.argv) > 2 else src.replace("_result.json", "_report.pdf")
    generate_pdf(src, dest)
    print("Done.")


if __name__ == "__main__":
    main()
