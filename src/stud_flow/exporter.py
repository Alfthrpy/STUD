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


# ── HTML template ─────────────────────────────────────────────────────────────

def _build_html(course_name: str, data_json: str, visjs_src: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{course_name} &mdash; Knowledge Explorer</title>
  <script>{visjs_src}</script>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

    :root {{
      --bg:       #0b0f19;
      --panel:    #111827;
      --card:     #1a2035;
      --border:   #1e2a42;
      --accent:   #818cf8;
      --accent2:  #f59e0b;
      --text:     #e2e8f0;
      --muted:    #64748b;
      --dim:      #334155;
      --radius:   12px;
    }}

    html, body {{
      width: 100%; height: 100%;
      overflow: hidden;
      background: var(--bg);
      color: var(--text);
      font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    }}

    /* ═══════════════════════════════════════════
       TOPBAR
    ═══════════════════════════════════════════ */
    #topbar {{
      position: fixed; top: 0; left: 0; right: 0;
      z-index: 300; height: 48px;
      display: flex; align-items: center; gap: clamp(8px, 2vw, 16px);
      padding: 0 clamp(12px, 3vw, 24px);
      background: rgba(11,15,25,0.95);
      backdrop-filter: blur(16px);
      border-bottom: 1px solid var(--border);
    }}
    #topbar h1 {{
      font-size: clamp(0.72rem, 1.4vw, 0.95rem);
      font-weight: 700;
      background: linear-gradient(135deg, var(--accent), #a78bfa);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
      background-clip: text;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      max-width: clamp(120px, 35vw, 400px);
    }}
    .topbar-sub {{
      font-size: 0.68rem; color: var(--muted); white-space: nowrap;
    }}
    .topbar-hint {{
      margin-left: auto; font-size: 0.68rem; color: var(--dim);
      transition: opacity 0.4s; white-space: nowrap;
    }}
    @media (max-width: 560px) {{ .topbar-hint {{ display: none; }} }}

    /* ═══════════════════════════════════════════
       GRAPH
    ═══════════════════════════════════════════ */
    #graph-wrap {{
      position: fixed; top: 48px; left: 0; right: 0; bottom: 0;
    }}
    #network-container {{ width: 100%; height: 100%; }}

    /* ═══════════════════════════════════════════
       PRESENTATION OVERLAY
       Full-screen, flex-column, NO scroll at any level
    ═══════════════════════════════════════════ */
    #presentation-overlay {{
      position: fixed; top: 48px; left: 0; right: 0; bottom: 0;
      background: rgba(11,15,25,0.97);
      backdrop-filter: blur(12px);
      z-index: 400;
      display: none;          /* shown as 'flex' when active */
      flex-direction: column;
    }}

    /* ── Pres Header ── */
    #pres-header {{
      flex-shrink: 0;
      padding: clamp(10px, 1.8vh, 22px) clamp(14px, 4vw, 60px) clamp(8px, 1.2vh, 14px);
      border-bottom: 1px solid var(--border);
      display: flex; gap: 12px; align-items: flex-start;
    }}
    #pres-header .info {{ flex: 1; min-width: 0; }}

    #panel-badge {{
      display: inline-block;
      font-size: 0.62rem; font-weight: 700;
      padding: 3px 11px; border-radius: 20px;
      letter-spacing: 0.1em; text-transform: uppercase;
      margin-bottom: clamp(4px, 0.8vh, 8px);
    }}
    #panel-title {{
      font-size: clamp(0.95rem, 2.2vw, 1.65rem);
      font-weight: 700; color: #fff; line-height: 1.2;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }}
    #panel-deps {{
      display: flex; flex-wrap: wrap; gap: 6px;
      margin-top: clamp(4px, 0.7vh, 8px);
    }}
    .dep-chip {{
      font-size: 0.66rem; padding: 3px 11px;
      background: rgba(129,140,248,0.08);
      border: 1px solid rgba(129,140,248,0.2);
      border-radius: 20px; cursor: pointer; color: var(--accent);
      transition: all 0.18s;
    }}
    .dep-chip:hover {{ background: var(--accent); color: #fff; border-color: var(--accent); }}

    .close-btn {{
      flex-shrink: 0; align-self: flex-start;
      background: rgba(129,140,248,0.08); border: 1px solid var(--border);
      color: var(--muted); border-radius: 8px;
      width: clamp(30px, 3.5vw, 38px); height: clamp(30px, 3.5vw, 38px);
      display: flex; align-items: center; justify-content: center;
      cursor: pointer; font-size: 0.95rem; transition: all 0.18s;
    }}
    .close-btn:hover {{ border-color: #fb7185; background: #fb7185; color: #fff; }}

    @media (max-width: 680px) {{ #panel-deps {{ display: none; }} }}

    /* ── Slide body: fills remaining vertical space ── */
    #pres-body {{
      flex: 1;
      min-height: 0;           /* critical: prevents flex child from overflowing */
      margin: clamp(8px, 1.4vh, 18px) clamp(12px, 3vw, 50px) 0;
      position: relative;
    }}

    /* ── THE SLIDE CANVAS ──
       Absolutely fills #pres-body.
       flex-column + overflow:hidden = nothing ever scrolls.
    ── */
    .slide-canvas {{
      position: absolute; top: 0; left: 0; right: 0; bottom: 0;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      box-shadow: 0 20px 50px rgba(0,0,0,0.5);
      padding: clamp(16px, 2.2vh, 38px) clamp(18px, 3.2vw, 56px);
      display: flex;
      flex-direction: column;
      overflow: hidden;       /* nothing leaks out */
    }}

    /* ── Slide sections (in flow, no absolute positioning) ── */

    .slide-badge {{
      flex-shrink: 0;
      color: var(--accent);
      font-size: clamp(0.56rem, 0.82vw, 0.8rem);
      letter-spacing: 0.18em; font-weight: 700; text-transform: uppercase;
      margin-bottom: clamp(4px, 0.7vh, 10px);
    }}

    .slide-title {{
      flex-shrink: 0;
      font-size: clamp(1.05rem, 2vw, 1.9rem);
      font-weight: 700; color: #fff; line-height: 1.25;
      margin-bottom: clamp(8px, 1.3vh, 22px);
      overflow: hidden;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
    }}

    /* Content area — fills all remaining space */
    .slide-content {{
      flex: 1;
      min-height: 0;
      display: flex;
      gap: clamp(14px, 2.2vw, 44px);
      overflow: hidden;
    }}

    .slide-col {{
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: clamp(8px, 1.2vh, 14px);
      overflow: hidden;
    }}
    .slide-col-right {{
      border-left: 1px dashed rgba(30,42,66,0.8);
      padding-left: clamp(14px, 2.2vw, 38px);
    }}

    /* Speaker note: LAST child in slide-canvas flex column.
       It's in normal flow — no more absolute overlap. */
    .slide-speaker-note {{
      flex-shrink: 0;
      margin-top: clamp(7px, 1vh, 13px);
      padding: clamp(6px, 0.9vh, 10px) clamp(10px, 1.5vw, 16px);
      background: rgba(100,116,139,0.07);
      border-radius: 6px;
      border-left: 2px solid rgba(100,116,139,0.3);
      font-size: clamp(0.64rem, 0.86vw, 0.78rem);
      color: var(--muted); font-style: italic; line-height: 1.4;
      overflow: hidden;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
    }}

    /* ── Intro slide layout ── */
    /* core-truth + intro-cards are direct children of slide-canvas */

    .core-truth {{
      flex-shrink: 0;
      background: rgba(129,140,248,0.06);
      border-left: 4px solid var(--accent);
      border-radius: 0 var(--radius) var(--radius) 0;
      padding: clamp(10px, 1.5vh, 22px) clamp(14px, 2vw, 28px);
      font-size: clamp(0.88rem, 1.35vw, 1.2rem);
      font-style: italic; color: #c7d2fe; line-height: 1.55;
      margin-bottom: clamp(10px, 1.5vh, 20px);
      overflow: hidden;
      display: -webkit-box;
      -webkit-line-clamp: 3;
      -webkit-box-orient: vertical;
    }}

    .intro-cards {{
      flex: 1;
      min-height: 0;
      display: flex;
      gap: clamp(10px, 1.8vw, 22px);
      overflow: hidden;
    }}

    /* ── Context cards ── */
    .context-card {{
      flex: 1;
      min-height: 0;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: clamp(12px, 1.7vh, 22px) clamp(12px, 1.8vw, 22px);
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }}
    .context-card h4 {{
      flex-shrink: 0;
      font-size: clamp(0.56rem, 0.8vw, 0.76rem);
      font-weight: 700; text-transform: uppercase; letter-spacing: 0.1em;
      margin-bottom: clamp(6px, 0.8vh, 11px);
    }}
    .context-card.card-why h4      {{ color: #60a5fa; }}
    .context-card.card-opp h4      {{ color: #34d399; }}
    .context-card.card-disaster h4 {{ color: #fb7185; }}
    .context-card p {{
      flex: 1; min-height: 0;
      font-size: clamp(0.74rem, 1.1vw, 0.96rem);
      line-height: 1.6; color: var(--text);
      overflow: hidden;
      display: -webkit-box;
      -webkit-line-clamp: 7;
      -webkit-box-orient: vertical;
    }}

    /* ── Explanation paragraph ── */
    .article-para {{
      font-size: clamp(0.78rem, 1.2vw, 1.02rem);
      line-height: 1.65; color: #cbd5e1;
      overflow: hidden;
      display: -webkit-box;
      -webkit-line-clamp: 8;
      -webkit-box-orient: vertical;
    }}

    /* ── Bullet list ── */
    .article-bullets {{
      list-style: none;
      display: flex; flex-direction: column;
      gap: clamp(6px, 1vh, 14px);
      flex: 1; min-height: 0; overflow: hidden;
    }}
    .article-bullets li {{
      font-size: clamp(0.76rem, 1.15vw, 0.98rem);
      line-height: 1.5;
      padding-left: clamp(14px, 1.8vw, 22px);
      position: relative; color: var(--text);
      overflow: hidden;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
    }}
    /* Image-slide variant: more lines per bullet, no explanation to compete with */
    .article-bullets--img li {{
      -webkit-line-clamp: 3;
      font-size: clamp(0.8rem, 1.2vw, 1.02rem);
      line-height: 1.55;
    }}
    .article-bullets li::before {{
      content: '';
      position: absolute; left: 0; top: 8px;
      width: clamp(6px, 0.9vw, 8px); height: clamp(6px, 0.9vw, 8px);
      border-radius: 50%; background: var(--accent2); opacity: 0.9;
    }}
    /* Image column: slightly wider to give image room */
    .slide-col--img {{
      flex: 0 0 42%;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: clamp(8px, 1.2vh, 14px);
      overflow: hidden;
    }}

    /* ── Illustration ── */
    /* Default (legacy): inline thumbnail inside a column */
    .slide-illustration {{
      flex-shrink: 0;
      width: 100%;
      max-height: clamp(140px, 22vh, 220px);
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      background: rgba(11, 15, 25, 0.4);
      border: 1px dashed rgba(129, 140, 248, 0.2);
      border-radius: var(--radius);
      padding: clamp(4px, 0.6vh, 8px);
      margin-bottom: clamp(10px, 1.5vh, 16px);
      overflow: hidden;
    }}
    /* Panel variant: fills right column entirely */
    .slide-illustration--panel {{
      flex: 1;
      min-height: 0;
      width: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: rgba(11, 15, 25, 0.4);
      border: 1px dashed rgba(129, 140, 248, 0.2);
      border-radius: var(--radius);
      padding: clamp(6px, 1vh, 12px);
      overflow: hidden;
    }}
    .slide-img {{
      max-width: 100%;
      height: 100%;
      min-height: 0;
      flex: 1;
      object-fit: contain;
      border-radius: calc(var(--radius) - 4px);
    }}
    .slide-img-caption {{
      flex-shrink: 0;
      margin-top: 4px;
      font-size: clamp(0.55rem, 0.75vw, 0.7rem);
      color: var(--muted);
      text-align: center;
      line-height: 1.3;
    }}
    .slide-img-attr {{ font-style: italic; opacity: 0.8; }}

    /* ── Example card ── */
    .example-card {{
      flex-shrink: 0;
      background: rgba(245,158,11,0.06);
      border: 1px solid rgba(245,158,11,0.2);
      border-radius: calc(var(--radius) - 2px);
      padding: clamp(9px, 1.2vh, 15px) clamp(11px, 1.6vw, 19px);
      overflow: hidden;
    }}
    .example-card h4 {{
      font-size: clamp(0.56rem, 0.8vw, 0.76rem);
      font-weight: 700; text-transform: uppercase;
      letter-spacing: 0.1em; color: #f59e0b;
      margin-bottom: clamp(3px, 0.5vh, 6px);
    }}
    .example-card p {{
      font-size: clamp(0.72rem, 1.05vw, 0.88rem);
      line-height: 1.55; color: var(--text);
      overflow: hidden;
      display: -webkit-box;
      -webkit-line-clamp: 3;
      -webkit-box-orient: vertical;
    }}

    /* Concept links (linkified text) */
    .concept-link {{
      color: var(--accent);
      border-bottom: 1px dashed rgba(129,140,248,0.4);
      cursor: pointer; transition: all 0.15s; text-decoration: none;
    }}
    .concept-link:hover {{ color: var(--accent2); border-color: var(--accent2); }}

    /* ── Paginator footer ── */
    #pres-footer {{
      flex-shrink: 0;
      height: clamp(52px, 8.5vh, 76px);
      display: flex;
      justify-content: center; align-items: center;
      gap: clamp(12px, 2.5vw, 32px);
      border-top: 1px solid var(--border);
    }}
    .nav-btn {{
      background: rgba(255,255,255,0.05);
      border: 1px solid var(--border); color: #fff;
      padding: clamp(7px, 1vh, 12px) clamp(12px, 2vw, 26px);
      border-radius: 40px; cursor: pointer;
      font-size: clamp(0.78rem, 1vw, 0.98rem);
      font-weight: 600;
      min-width: clamp(70px, 9vw, 125px);
      transition: all 0.2s;
    }}
    .nav-btn:hover:not(:disabled) {{
      background: var(--accent); border-color: var(--accent);
      transform: scale(1.05);
      box-shadow: 0 8px 20px rgba(129,140,248,0.28);
    }}
    .nav-btn:disabled {{ opacity: 0.18; cursor: not-allowed; transform: none; }}

    #slide-dots {{
      display: flex; gap: clamp(6px, 1vw, 10px); align-items: center;
      flex-wrap: wrap; justify-content: center; max-width: 40vw;
    }}
    .dot {{
      width: clamp(7px, 0.9vw, 11px); height: clamp(7px, 0.9vw, 11px);
      border-radius: 50%; background: var(--border); cursor: pointer;
      transition: all 0.3s cubic-bezier(0.34, 1.56, 0.64, 1);
      flex-shrink: 0;
    }}
    .dot.active {{
      background: var(--accent); transform: scale(1.5);
      box-shadow: 0 0 10px var(--accent);
    }}

    /* ═══════════════════════════════════════════
       MOBILE OVERRIDES  (≤ 720px)
    ═══════════════════════════════════════════ */
    @media (max-width: 720px) {{
      #pres-header {{ padding: 9px 12px 7px; gap: 8px; }}
      #pres-body {{ margin: 7px 8px 0; }}
      .slide-canvas {{ padding: 12px 14px; border-radius: 8px; }}

      /* Stack slide columns */
      .slide-content {{ flex-direction: column; gap: 10px; }}
      .slide-col-right {{
        border-left: none; padding-left: 0;
        border-top: 1px dashed rgba(30,42,66,0.6);
        padding-top: 10px;
      }}

      /* Stack intro cards */
      .intro-cards {{ flex-direction: column; gap: 8px; }}

      /* Tighten line clamps */
      .article-para   {{ -webkit-line-clamp: 4; }}
      .context-card p {{ -webkit-line-clamp: 4; }}
      .article-bullets li {{ -webkit-line-clamp: 3; }}
      .slide-speaker-note {{ -webkit-line-clamp: 1; }}
      .core-truth {{ -webkit-line-clamp: 2; }}
    }}
  </style>
</head>
<body>

<!-- ── Topbar ── -->
<div id="topbar">
  <h1>{course_name}</h1>
  <span class="topbar-sub" id="integrity-display"></span>
  <span class="topbar-hint" id="hint-text">Click any concept to explore</span>
</div>

<!-- ── Fullscreen graph ── -->
<div id="graph-wrap">
  <div id="network-container"></div>
</div>

<!-- ── Presentation Overlay ── -->
<div id="presentation-overlay">

  <div id="pres-header">
    <div class="info">
      <span id="panel-badge"></span>
      <div id="panel-title"></div>
      <div id="panel-deps"></div>
    </div>
    <button class="close-btn" onclick="closePres()" title="Close (Esc)">&#x2715;</button>
  </div>

  <div id="pres-body">
    <!-- slide-canvas filled by JS -->
    <div id="slide-canvas" class="slide-canvas"></div>
  </div>

  <div id="pres-footer">
    <button id="btn-prev" class="nav-btn" onclick="prevSlide()">&#8592; Prev</button>
    <div id="slide-dots"></div>
    <button id="btn-next" class="nav-btn" onclick="nextSlide()">Next &#8594;</button>
  </div>

</div>

<!-- ── Injected data ── -->
<script>window.COURSE_DATA = {data_json};</script>

<!-- ── App logic ── -->
<script>
(function () {{
  "use strict";

  const DATA        = window.COURSE_DATA;
  const concepts    = DATA.concept_tree.verified_concept_tree;
  const decks       = DATA.slide_decks;
  const gatewayDeck = DATA.gateway_deck || null;

  // ── Lookup maps ─────────────────────────────────────────────────────────
  const conceptById = {{}};
  concepts.forEach(c => conceptById[c.id] = c);

  // FIX: deck.concept_id is slugified from concept.name, NOT from concept.id.
  // Build index by deck's own concept_id, then fall back to slugify(concept.name).
  function slugify(s) {{
    return s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  }}
  const deckByConceptId = {{}};
  decks.forEach(d => deckByConceptId[d.concept_id] = d);

  function findDeck(concept) {{
    return deckByConceptId[concept.id]           // exact id match
        || deckByConceptId[slugify(concept.name)] // slug(name) fallback
        || null;
  }}

  // Integrity display
  document.getElementById('integrity-display').textContent =
    'Integrity ' + (DATA.integrity_score * 100).toFixed(0) + '%';

  // ── Vis.js ──────────────────────────────────────────────────────────────
  // ── Constants ────────────────────────────────────────────────────────
  const CORE_BG  = 'rgba(99,102,241,0.85)';
  const CORE_BD  = 'rgba(129,140,248,0.9)';
  const EXT_BG   = 'rgba(51,65,85,0.7)';
  const EXT_BD   = 'rgba(71,85,105,0.6)';
  const DIM_BG   = 'rgba(30,42,66,0.15)';
  const DIM_BD   = 'rgba(30,42,66,0.1)';
  const DIM_FONT = 'rgba(100,116,139,0.15)';
  const DIM_EDGE = 'rgba(30,42,66,0.06)';
  const GW_ID    = '__course_gateway__';   // gateway node id

  // ── Gateway node ─────────────────────────────────────────────────
  const gatewayNodeDef = {{
    id:    GW_ID,
    label: DATA.course_name,
    level: 0,
    color: {{
      background: 'rgba(139,92,246,0.88)',
      border:     'rgba(196,181,253,1)',
      highlight:  {{ background: 'rgba(167,139,250,1)',  border: '#fff' }},
      hover:      {{ background: 'rgba(167,139,250,0.95)', border: '#fff' }},
    }},
    font:        {{ color: '#fff', size: 16, bold: true, face: "'Segoe UI', system-ui, sans-serif" }},
    borderWidth: 3,
    borderWidthSelected: 4,
    shape:  'box',
    margin: {{ top: 14, bottom: 14, left: 22, right: 22 }},
    shadow: {{ enabled: true, color: 'rgba(139,92,246,0.45)', size: 18, x: 0, y: 4 }},
  }};

  const visNodes = new vis.DataSet([gatewayNodeDef, ...concepts.map(c => ({{
    id:    c.id,
    label: c.name,
    color: {{
      background: c.is_core ? CORE_BG : EXT_BG,
      border:     c.is_core ? CORE_BD : EXT_BD,
      highlight: {{ background: 'rgba(245,158,11,0.9)', border: 'rgba(251,191,36,1)' }},
      hover:     {{ background: 'rgba(129,140,248,0.95)', border: 'rgba(165,180,252,1)' }},
    }},
    font: {{ color: '#e2e8f0', size: c.is_core ? 14 : 12, face: "'Segoe UI', system-ui, sans-serif" }},
    borderWidth: c.is_core ? 2 : 1,
    borderWidthSelected: 3,
    shape: 'box',
    margin: {{ top: 10, bottom: 10, left: 16, right: 16 }},
  }})]);

  const visEdges = new vis.DataSet([]);

  // Concept dependency edges (prerequisite → dependent)
  concepts.forEach(c => {{
    (c.depends_on || []).forEach(depId => {{
      visEdges.add({{
        id:     depId + '->' + c.id,
        from:   depId, to: c.id,
        arrows: {{ to: {{ enabled: true, scaleFactor: 0.6, type: 'arrow' }} }},
        color:  {{ color: 'rgba(99,102,241,0.35)', highlight: 'rgba(129,140,248,0.85)' }},
        smooth: {{ type: 'cubicBezier', forceDirection: 'vertical', roundness: 0.4 }},
        width: 1.5,
      }});
    }});
  }});

  // Gateway → root concept edges (dashed violet — "recommended entry")
  const rootConcepts = concepts.filter(c => !c.depends_on || c.depends_on.length === 0);
  rootConcepts.forEach(c => {{
    visEdges.add({{
      id:     GW_ID + '->' + c.id,
      from:   GW_ID, to: c.id,
      arrows: {{ to: {{ enabled: true, scaleFactor: 0.7, type: 'arrow' }} }},
      color:  {{ color: 'rgba(139,92,246,0.5)', highlight: 'rgba(196,181,253,0.9)' }},
      dashes: [8, 5],
      smooth: {{ type: 'cubicBezier', forceDirection: 'vertical', roundness: 0.35 }},
      width: 2,
    }});
  }});

  const network = new vis.Network(
    document.getElementById('network-container'),
    {{ nodes: visNodes, edges: visEdges }},
    {{
      layout: {{
        hierarchical: {{
          enabled:              true,
          direction:            'UD',
          sortMethod:           'directed',
          levelSeparation:      130,
          nodeSpacing:          110,
          treeSpacing:          200,
          parentCentralization: true,
          edgeMinimization:     true,
          blockShifting:        true,
          shakeTowards:         'leaves',
        }},
      }},
      physics: {{
        enabled: true,
        hierarchicalRepulsion: {{
          nodeDistance:   120,
          centralGravity: 0.0,
          springLength:   110,
          springConstant: 0.01,
          damping:        0.09,
        }},
        solver: 'hierarchicalRepulsion',
        stabilization: {{ enabled: true, iterations: 120, fit: true }},
      }},
      interaction: {{
        hover: true, tooltipDelay: 200,
        zoomView: true, dragView: true, dragNodes: true,
        multiselect: false, navigationButtons: false,
      }},
      nodes: {{ shapeProperties: {{ borderRadius: 8 }} }},
    }}
  );

  network.on('stabilized', () => network.setOptions({{ physics: {{ enabled: false }} }}));
  network.once('afterDrawing', () => {{
    setTimeout(() => network.fit({{ animation: {{ duration: 800, easingFunction: 'easeInOutQuad' }} }}), 300);
  }});

  // ── Zen Mode ────────────────────────────────────────────────────────────
  let zenActive = false;

  function getNeighbourIds(nodeId) {{
    const s = new Set([nodeId]);
    const c = conceptById[nodeId];
    if (c) (c.depends_on || []).forEach(d => s.add(d));
    concepts.forEach(c2 => {{ if ((c2.depends_on || []).includes(nodeId)) s.add(c2.id); }});
    return s;
  }}

  function activateZen(nodeId) {{
    zenActive = true;
    const nb = getNeighbourIds(nodeId);
    const nu = concepts.map(c => {{
      const bright = nb.has(c.id);
      return {{
        id: c.id,
        color: bright
          ? {{ background: c.is_core ? CORE_BG : EXT_BG, border: c.is_core ? CORE_BD : EXT_BD,
               highlight: {{ background: 'rgba(245,158,11,0.9)', border: 'rgba(251,191,36,1)' }},
               hover: {{ background: 'rgba(129,140,248,0.95)', border: 'rgba(165,180,252,1)' }} }}
          : {{ background: DIM_BG, border: DIM_BD,
               highlight: {{ background: DIM_BG, border: DIM_BD }},
               hover:     {{ background: DIM_BG, border: DIM_BD }} }},
        font: {{ color: bright ? '#e2e8f0' : DIM_FONT, size: c.is_core ? 14 : 12 }},
      }};
    }});
    const eu = [];
    visEdges.forEach(e => {{
      const ok = nb.has(e.from) && nb.has(e.to);
      eu.push({{ id: e.id, color: {{ color: ok ? 'rgba(129,140,248,0.5)' : DIM_EDGE }}, width: ok ? 2 : 0.5 }});
    }});
    visNodes.update(nu);
    visEdges.update(eu);
    network.selectNodes([nodeId]);
  }}

  function deactivateZen() {{
    if (!zenActive) return;
    zenActive = false;
    const nu = concepts.map(c => ({{
      id: c.id,
      color: {{
        background: c.is_core ? CORE_BG : EXT_BG,
        border:     c.is_core ? CORE_BD : EXT_BD,
        highlight: {{ background: 'rgba(245,158,11,0.9)', border: 'rgba(251,191,36,1)' }},
        hover:     {{ background: 'rgba(129,140,248,0.95)', border: 'rgba(165,180,252,1)' }},
      }},
      font: {{ color: '#e2e8f0', size: c.is_core ? 14 : 12 }},
    }}));
    // Restore gateway node style
    visNodes.update([{{ id: GW_ID,
      color: {{ background: 'rgba(139,92,246,0.88)', border: 'rgba(196,181,253,1)',
                highlight: {{ background: 'rgba(167,139,250,1)', border: '#fff' }},
                hover: {{ background: 'rgba(167,139,250,0.95)', border: '#fff' }} }} }}]);
    const eu = [];
    visEdges.forEach(e => {{
      const isGw = e.from === GW_ID || e.to === GW_ID;
      eu.push({{ id: e.id,
        color: {{ color: isGw ? 'rgba(139,92,246,0.5)' : 'rgba(99,102,241,0.35)' }},
        width: isGw ? 2 : 1.5 }});
    }});
    visNodes.update(nu);
    visEdges.update(eu);
    network.unselectAll();
  }}

  // ── Gateway zen: highlight only root concepts ─────────────────────────────
  function activateGatewayZen() {{
    zenActive = true;
    const rootIds = new Set(rootConcepts.map(c => c.id));
    rootIds.add(GW_ID);
    const nu = concepts.map(c => {{
      const bright = rootIds.has(c.id);
      return {{
        id: c.id,
        color: bright
          ? {{ background: c.is_core ? CORE_BG : EXT_BG, border: c.is_core ? CORE_BD : EXT_BD,
               highlight: {{ background: 'rgba(245,158,11,0.9)', border: 'rgba(251,191,36,1)' }},
               hover: {{ background: 'rgba(129,140,248,0.95)', border: 'rgba(165,180,252,1)' }} }}
          : {{ background: DIM_BG, border: DIM_BD,
               highlight: {{ background: DIM_BG, border: DIM_BD }},
               hover:     {{ background: DIM_BG, border: DIM_BD }} }},
        font: {{ color: bright ? '#e2e8f0' : DIM_FONT, size: c.is_core ? 14 : 12 }},
      }};
    }});
    const eu = [];
    visEdges.forEach(e => {{
      const isGwEdge = e.from === GW_ID && rootIds.has(e.to);
      eu.push({{ id: e.id,
        color: {{ color: isGwEdge ? 'rgba(196,181,253,0.85)' : DIM_EDGE }},
        width: isGwEdge ? 2.5 : 0.4 }});
    }});
    visNodes.update(nu);
    visEdges.update(eu);
    network.selectNodes([GW_ID]);
  }}

  // ── Graph click ──────────────────────────────────────────────────────
  network.on('click', params => {{
    if (params.nodes.length) {{
      const nodeId = params.nodes[0];
      if (nodeId === GW_ID) openGatewayDeck();
      else openConcept(nodeId);
    }} else {{
      closePres();
    }}
  }});

  // ── Presentation engine ──────────────────────────────────────────────────
  window.loadConcept = openConcept;
  let presSlides = [], presIndex = 0;

  // ── Shared: build HTML for one deck slide object ───────────────────────
  function buildDeckSlideHtml(s) {{
    const hasIllustration = !!s.illustration_url;
    const hasBullets      = s.body && s.body.length;
    const hasText         = s.explanation || s.example;
    let html = '<div class="slide-content">';
    if (hasIllustration) {{
      html += '<div class="slide-col">';
      if (hasBullets) {{
        html += '<ul class="article-bullets article-bullets--img">';
        s.body.forEach(b => {{ html += '<li>' + b + '</li>'; }});
        html += '</ul>';
      }}
      if (s.example) html += '<div class="example-card"><h4>Contoh Nyata</h4><p>' + s.example + '</p></div>';
      html += '</div>';
      html += '<div class="slide-col--img slide-col-right"><div class="slide-illustration--panel">';
      html += '<img src="' + escHtml(s.illustration_url) + '" class="slide-img" loading="lazy" />';
      let cap = '';
      if (s.illustration_caption)     cap += escHtml(s.illustration_caption);
      if (s.illustration_attribution) cap += '<br><span class="slide-img-attr">' + escHtml(s.illustration_attribution) + '</span>';
      if (cap) html += '<div class="slide-img-caption">' + cap + '</div>';
      html += '</div></div>';
    }} else {{
      if (hasText) {{
        html += '<div class="slide-col">';
        if (s.explanation) html += '<div class="article-para">'  + s.explanation + '</div>';
        if (s.example)     html += '<div class="example-card"><h4>Contoh Nyata</h4><p>' + s.example + '</p></div>';
        html += '</div>';
      }}
      if (hasBullets) {{
        html += '<div class="slide-col' + (hasText ? ' slide-col-right' : '') + '">';
        html += '<ul class="article-bullets">';
        s.body.forEach(b => {{ html += '<li>' + b + '</li>'; }});
        html += '</ul></div>';
      }}
    }}
    return html + '</div>';
  }}

  // ── Gateway deck open ───────────────────────────────────────────────
  function openGatewayDeck() {{
    if (!gatewayDeck) return;
    activateGatewayZen();
    const badge = document.getElementById('panel-badge');
    badge.textContent = 'Pengantar Kursus';
    badge.style.cssText = 'color:#8b5cf6;background:rgba(139,92,246,0.15);border:1px solid rgba(139,92,246,0.35);display:inline-block;font-size:0.62rem;font-weight:700;padding:3px 11px;border-radius:20px;letter-spacing:0.1em;text-transform:uppercase;margin-bottom:6px;';
    document.getElementById('panel-title').textContent = DATA.course_name;
    document.getElementById('panel-deps').innerHTML = '';
    presSlides = gatewayDeck.slides.map(s => ({{
      badge:       formatSectionType(s.section_type),
      title:       s.title || '',
      html:        buildDeckSlideHtml(s),
      speakerNote: s.speaker_note || '',
    }}));
    presIndex = 0;
    renderSlide();
    document.getElementById('presentation-overlay').style.display = 'flex';
    document.getElementById('hint-text').style.opacity = '0';
  }}

  function openConcept(conceptId) {{
    const concept = conceptById[conceptId];
    if (!concept) return;
    const deck = findDeck(concept);

    activateZen(conceptId);

    // Header: badge
    const badge = document.getElementById('panel-badge');
    badge.textContent = concept.is_core ? 'Core Concept' : 'Extended';
    if (concept.is_core) {{
      badge.style.cssText = 'color:var(--accent);background:rgba(129,140,248,0.15);border:1px solid rgba(129,140,248,0.3);display:inline-block;font-size:0.62rem;font-weight:700;padding:3px 11px;border-radius:20px;letter-spacing:0.1em;text-transform:uppercase;margin-bottom:6px;';
    }} else {{
      badge.style.cssText = 'color:var(--muted);background:rgba(100,116,139,0.15);border:1px solid rgba(100,116,139,0.2);display:inline-block;font-size:0.62rem;font-weight:700;padding:3px 11px;border-radius:20px;letter-spacing:0.1em;text-transform:uppercase;margin-bottom:6px;';
    }}

    // Header: title
    document.getElementById('panel-title').textContent = concept.name;

    // Header: dependency chips
    const depsEl = document.getElementById('panel-deps');
    depsEl.innerHTML = '';
    (concept.depends_on || []).forEach(depId => {{
      const dep = conceptById[depId];
      if (!dep) return;
      const chip = document.createElement('span');
      chip.className = 'dep-chip';
      chip.textContent = dep.name;
      chip.onclick = () => openConcept(depId);
      depsEl.appendChild(chip);
    }});

    // ── Build slides array ──────────────────────────────────────────────

    presSlides = [];

    // Slide 0: Intro — core truth + context cards
    let introHtml = '';
    if (concept.core_truth) {{
      introHtml += '<div class="core-truth">' + escHtml(concept.core_truth) + '</div>';
    }}
    const hasIntroCards = concept.why || concept.opportunities || concept.disasters;
    if (hasIntroCards) {{
      introHtml += '<div class="intro-cards">';
      if (concept.why)           introHtml += '<div class="context-card card-why"><h4>Mengapa Penting?</h4><p>'        + concept.why           + '</p></div>';
      if (concept.opportunities) introHtml += '<div class="context-card card-opp"><h4>Peluang &amp; Aplikasi</h4><p>' + concept.opportunities  + '</p></div>';
      if (concept.disasters)     introHtml += '<div class="context-card card-disaster"><h4>Risiko Jika Diabaikan</h4><p>' + concept.disasters  + '</p></div>';
      introHtml += '</div>';
    }}

    presSlides.push({{
      badge: '— PENGANTAR KONSEPTUAL —',
      title: concept.name,
      html: introHtml,
      speakerNote: '',
    }});

    // Content slides from deck
    if (deck && deck.slides) {{
      deck.slides.forEach(s => {{
        presSlides.push({{
          badge: formatSectionType(s.section_type),
          title: s.title || '',
          html:  buildDeckSlideHtml(s),
          speakerNote: s.speaker_note || '',
        }});
      }});
    }}

    presIndex = 0;
    renderSlide();

    document.getElementById('presentation-overlay').style.display = 'flex';
    document.getElementById('hint-text').style.opacity = '0';
  }}

  // ── Render one slide ─────────────────────────────────────────────────────
  function renderSlide() {{
    if (!presSlides.length) return;
    const s = presSlides[presIndex];
    const canvas = document.getElementById('slide-canvas');

    // Build HTML: badge → title → content → speaker note (all in flow)
    let html = '<div class="slide-badge">' + s.badge + '</div>';
    if (s.title) html += '<div class="slide-title">' + s.title + '</div>';
    html += s.html;
    // Speaker note is the LAST element — no absolute positioning, just flex-shrink:0
    if (s.speakerNote) {{
      html += '<div class="slide-speaker-note">💡 ' + escHtml(s.speakerNote) + '</div>';
    }}

    // Fade transition
    canvas.style.transition = 'none';
    canvas.style.opacity = '0';
    canvas.style.transform = 'translateY(7px)';
    setTimeout(() => {{
      canvas.innerHTML = html;
      canvas.style.transition = 'opacity 0.22s ease, transform 0.22s ease';
      canvas.style.opacity = '1';
      canvas.style.transform = 'translateY(0)';
    }}, 140);

    // Nav state
    document.getElementById('btn-prev').disabled = (presIndex === 0);
    document.getElementById('btn-next').disabled = (presIndex === presSlides.length - 1);

    // Dots
    const dotsEl = document.getElementById('slide-dots');
    dotsEl.innerHTML = '';
    presSlides.forEach((_, i) => {{
      const d = document.createElement('div');
      d.className = 'dot' + (i === presIndex ? ' active' : '');
      d.onclick = () => {{ presIndex = i; renderSlide(); }};
      dotsEl.appendChild(d);
    }});
  }}

  window.nextSlide = function() {{ if (presIndex < presSlides.length - 1) {{ presIndex++; renderSlide(); }} }};
  window.prevSlide = function() {{ if (presIndex > 0) {{ presIndex--; renderSlide(); }} }};

  window.closePres = function() {{
    const overlay = document.getElementById('presentation-overlay');
    overlay.style.transition = 'opacity 0.22s ease';
    overlay.style.opacity = '0';
    setTimeout(() => {{
      overlay.style.display = 'none';
      overlay.style.opacity = '';
      overlay.style.transition = '';
    }}, 240);
    document.getElementById('hint-text').style.opacity = '1';
    deactivateZen();
  }};

  // ── Helpers ──────────────────────────────────────────────────────────────
  function escHtml(str) {{
    const d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
  }}

  function formatSectionType(type) {{
    const map = {{
      'why':               '— WHY —',
      'core':              '— CORE —',
      'visual_hook':       '— ANALOGI —',
      'disasters':         '— RISIKO —',
      'opportunities':     '— PENERAPAN —',
      'course_intro':      '— PENGANTAR —',
      'irreducible_truths':'— FONDASI —',
      'learning_map':      '— PETA BELAJAR —',
      'starting_points':   '— MULAI DARI SINI —',
    }};
    return map[type] || '— ' + (type || '').replace(/_/g, ' ').toUpperCase() + ' —';
  }}

  // ── Keyboard shortcuts ────────────────────────────────────────────────────
  document.addEventListener('keydown', e => {{
    if (document.getElementById('presentation-overlay').style.display !== 'flex') return;
    if (e.key === 'Escape') closePres();
    if (e.key === 'ArrowRight' || e.key === ' ') {{ e.preventDefault(); nextSlide(); }}
    if (e.key === 'ArrowLeft') {{ e.preventDefault(); prevSlide(); }}
  }});

}})();
</script>

</body>
</html>
"""


# ── Main generator function ───────────────────────────────────────────────────

def generate_viewer(result_json_path: str, output_html_path: str) -> None:
    result_json_path = Path(result_json_path)
    output_html_path = Path(output_html_path)

    with open(result_json_path, encoding="utf-8") as f:
        data = json.load(f)

    all_concepts = data["concept_tree"]["verified_concept_tree"]

    # Linkify all text fields in slides (including explanation + example)
    data["slide_decks"] = _linkify_slides(data["slide_decks"], all_concepts)

    visjs_src = _fetch_visjs()

    data_json = json.dumps(data, ensure_ascii=False, indent=None)
    data_json = data_json.replace("</", "<\\/")

    html = _build_html(data["course_name"], data_json, visjs_src)

    output_html_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_html_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"  [OK] Viewer generated -> {output_html_path}")


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m stud_flow.exporter <result_json_path> [output_html_path]")
        sys.exit(1)

    src  = sys.argv[1]
    dest = sys.argv[2] if len(sys.argv) > 2 else src.replace("_result.json", "_interactive.html")
    generate_viewer(src, dest)
    print("Done.")