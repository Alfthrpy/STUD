"""
exporter.py — Interactive HTML Viewer Generator
================================================
Converts the pipeline's result JSON into a single, self-contained HTML file.

Fixes v2:
  - ID mismatch: deck lookup now falls back to slugify(concept.name) so every
    concept finds its slide deck even when concept.id ≠ deck.concept_id.
  - Slides are now true no-scroll slides: slide-canvas is position:absolute,
    flex-column, overflow:hidden; content is clamped to fit.
  - Speaker note lives in normal document flow (flex-shrink:0 at bottom),
    not position:absolute (which caused content overlap).
  - Fixed closePanel → closePres in canvas click handler.
  - Added linkify for 'explanation' and 'example' fields.
  - Full responsive design: clamp() throughout, mobile media queries,
    dep chips hidden on narrow screens, columns stack on mobile.

Usage (standalone):
    python -m stud_flow.exporter output/course_result.json

Usage (from main.py):
    from stud_flow.exporter import generate_viewer
    generate_viewer(result_json_path, output_html_path)
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

_VIS_CDN_URL = "https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"
_VIS_CACHE   = Path("output/_visjs_cache.js")


def _fetch_visjs() -> str:
    if _VIS_CACHE.exists() and _VIS_CACHE.stat().st_size > 10_000:
        print("  Using cached Vis.js ...")
        content = _VIS_CACHE.read_text(encoding="utf-8")
    else:
        print("  Downloading Vis.js (first time only) ...")
        with urllib.request.urlopen(_VIS_CDN_URL, timeout=30) as resp:
            content = resp.read().decode("utf-8")
        _VIS_CACHE.parent.mkdir(parents=True, exist_ok=True)
        _VIS_CACHE.write_text(content, encoding="utf-8")
        print("  Cached to", _VIS_CACHE)
    return content.replace("</script>", "<\\/script>")


# ── Text helpers ──────────────────────────────────────────────────────────────

def linkify_text(text: str, all_concepts: list[dict]) -> str:
    sorted_concepts = sorted(all_concepts, key=lambda c: len(c["name"]), reverse=True)
    for concept in sorted_concepts:
        name = concept["name"]
        cid  = concept["id"]
        pattern = re.compile(r'\b(' + re.escape(name) + r')\b', re.IGNORECASE)
        replacement = f'<a class="concept-link" onclick="loadConcept(\'{cid}\')">{name}</a>'
        text = pattern.sub(replacement, text)
    return text


def _linkify_slides(slide_decks: list[dict], all_concepts: list[dict]) -> list[dict]:
    """Walk all slide text fields and linkify concept name mentions."""
    import copy
    decks = copy.deepcopy(slide_decks)
    for deck in decks:
        for slide in deck.get("slides", []):
            slide["title"]        = linkify_text(slide.get("title", ""),        all_concepts)
            slide["speaker_note"] = linkify_text(slide.get("speaker_note", ""), all_concepts)
            slide["explanation"]  = linkify_text(slide.get("explanation", ""),  all_concepts)
            slide["example"]      = linkify_text(slide.get("example", ""),      all_concepts)
            slide["body"] = [linkify_text(b, all_concepts) for b in slide.get("body", [])]
    return decks


def _glossarify_text(text: str, glossary_entries: list[dict]) -> str:
    """Wrap glossary terms in a <span> with data-def tooltip.

    Runs after linkify, so we skip anything already inside an HTML tag
    by only matching terms in plain-text regions (no '<' before next '>').
    """
    # Sort longest first so multi-word terms match before their substrings
    sorted_entries = sorted(glossary_entries, key=lambda e: len(e["term"]), reverse=True)
    for entry in sorted_entries:
        term = entry["term"]
        definition = entry["definition"].replace('"', "&quot;")
        # Only match the term when NOT inside an HTML tag
        # Negative lookbehind: not preceded by '<' with no '>' in between
        pattern = re.compile(
            r'(?<![<\w])\b(' + re.escape(term) + r')\b(?![^<]*>)',
            re.IGNORECASE,
        )
        replacement = f'<span class="glossary-term" data-def="{definition}">\\1</span>'
        text = pattern.sub(replacement, text)
    return text


def _glossarify_slides(
    slide_decks: list[dict],
    glossary_entries: list[dict],
    gateway_deck: dict | None = None,
) -> tuple[list[dict], dict | None]:
    """Walk all slide text fields and wrap glossary terms with hover-tooltip spans.

    Returns the updated (slide_decks, gateway_deck) tuple.
    Runs after _linkify_slides so concept links are already in place.
    """
    if not glossary_entries:
        return slide_decks, gateway_deck

    import copy
    _FIELDS = ("title", "speaker_note", "explanation", "example")

    def _process_deck(deck: dict) -> dict:
        deck = copy.deepcopy(deck)
        for slide in deck.get("slides", []):
            for field in _FIELDS:
                slide[field] = _glossarify_text(slide.get(field, ""), glossary_entries)
            slide["body"] = [
                _glossarify_text(b, glossary_entries) for b in slide.get("body", [])
            ]
        return deck

    updated_decks = [_process_deck(d) for d in slide_decks]
    updated_gateway = _process_deck(gateway_deck) if gateway_deck else None
    return updated_decks, updated_gateway


# ── HTML template ─────────────────────────────────────────────────────────────

def _build_html(course_name: str, data_json: str, visjs_src: str) -> str:
    import os
    template_path = os.path.join(os.path.dirname(__file__), "templates", "interactive_viewer.html")
    with open(template_path, "r", encoding="utf-8") as f:
        html = f.read()
    # Gunakan regex agar toleran terhadap spasi tambahan dari HTML formatter
    import re
    html = re.sub(r'\{\s*course_name\s*\}', lambda _: course_name, html)
    html = re.sub(r'\{\s*data_json\s*\}', lambda _: data_json, html)
    html = re.sub(r'\{\s*visjs_src\s*\}', lambda _: visjs_src, html)
    return html


# ── Main generator function ───────────────────────────────────────────────────

def generate_viewer(result_json_path: str, output_html_path: str) -> None:
    result_json_path = Path(result_json_path)
    output_html_path = Path(output_html_path)

    with open(result_json_path, encoding="utf-8") as f:
        data = json.load(f)

    all_concepts = data["concept_tree"]["verified_concept_tree"]
    glossary_entries = data.get("glossary", {}).get("entries", [])

    # Step 1: linkify concept name mentions in slide text
    data["slide_decks"] = _linkify_slides(data["slide_decks"], all_concepts)

    # Step 2: wrap glossary terms with hover tooltip spans
    data["slide_decks"], data["gateway_deck"] = _glossarify_slides(
        data["slide_decks"],
        glossary_entries,
        gateway_deck=data.get("gateway_deck"),
    )

    visjs_src = _fetch_visjs()

    data_json = json.dumps(data, ensure_ascii=False, indent=None)
    data_json = data_json.replace("</", "<\\/")

    html = _build_html(data["course_name"], data_json, visjs_src)

    output_html_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_html_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"  [OK] Viewer generated -> {output_html_path}")
    if glossary_entries:
        print(f"  [OK] Glossary: {len(glossary_entries)} terms annotated in slides")


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m stud_flow.exporter <result_json_path> [output_html_path]")
        sys.exit(1)

    src  = sys.argv[1]
    dest = sys.argv[2] if len(sys.argv) > 2 else src.replace("_result.json", "_interactive.html")
    generate_viewer(src, dest)
    print("Done.")