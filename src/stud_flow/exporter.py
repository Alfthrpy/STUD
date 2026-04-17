"""
exporter.py — Interactive HTML Viewer Generator
================================================
Converts the pipeline's result JSON into a single, self-contained HTML file
that users can open in any browser without a web server.

Layout:
  - Default view  : concept graph fills the entire screen
  - On node click : slide presenter panel slides in from the right
  - Graph         : hierarchical top-down layout, static (no physics)
  - Slides        : PPT-style card with progress dots, keyboard navigation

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

# Vis.js Network bundle — downloaded once at generation time and embedded inline
_VIS_CDN_URL = "https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"


def _fetch_visjs() -> str:
    """
    Download the Vis.js minified bundle and return it as a string.
    Embedded inline so the HTML viewer works fully offline.
    Any closing </script> tags in the bundle are escaped to prevent
    premature termination of the surrounding script block.
    """
    print("  Downloading Vis.js (once per generation)...")
    with urllib.request.urlopen(_VIS_CDN_URL, timeout=30) as resp:
        content = resp.read().decode("utf-8")
    return content.replace("</script>", "<\\/script>")


# ── Text helpers ──────────────────────────────────────────────────────────────

def linkify_text(text: str, all_concepts: list[dict]) -> str:
    """
    Replace concept name mentions in text with clickable JS links.
    Longer names are matched first to avoid partial replacements.
    """
    sorted_concepts = sorted(all_concepts, key=lambda c: len(c["name"]), reverse=True)
    for concept in sorted_concepts:
        name = concept["name"]
        cid  = concept["id"]
        pattern = re.compile(r'\b(' + re.escape(name) + r')\b', re.IGNORECASE)
        replacement = (
            f'<a class="concept-link" onclick="loadConcept(\'{cid}\')">{name}</a>'
        )
        text = pattern.sub(replacement, text)
    return text


def _linkify_slides(slide_decks: list[dict], all_concepts: list[dict]) -> list[dict]:
    """Walk all slide text fields and linkify concept name mentions."""
    import copy
    decks = copy.deepcopy(slide_decks)
    for deck in decks:
        for slide in deck.get("slides", []):
            slide["title"] = linkify_text(slide.get("title", ""), all_concepts)
            slide["body"]  = [linkify_text(b, all_concepts) for b in slide.get("body", [])]
            slide["speaker_note"] = linkify_text(slide.get("speaker_note", ""), all_concepts)
    return decks


# ── HTML template ─────────────────────────────────────────────────────────────

def _build_html(course_name: str, data_json: str, visjs_src: str) -> str:
    """
    Build and return the complete standalone HTML viewer.

    Design:
      - Graph fullscreen on load, topbar is translucent glassmorphism
      - Clicking a node opens a slide overlay panel (60% width, slides from right)
      - Hierarchical top-down layout with physics disabled (clean, static tree)
      - Slide card with section label, title, bullets, speaker note, progress dots
      - Keyboard: ArrowLeft/Right navigate slides, Escape closes overlay
    """
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{course_name} &mdash; Knowledge Explorer</title>

  <!-- Vis.js embedded inline — no internet needed when viewing -->
  <script>{visjs_src}</script>

  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

    :root {{
      --bg:     #0d1117;
      --panel:  #161b27;
      --border: #222840;
      --accent: #7c83f5;
      --gold:   #f5a623;
      --text:   #dde3f0;
      --muted:  #7a82a0;
      --r:      10px;
    }}

    html, body {{
      width: 100%; height: 100%;
      overflow: hidden;
      background: var(--bg);
      color: var(--text);
      font-family: 'Segoe UI', system-ui, sans-serif;
    }}

    /* ── Topbar ── */
    #topbar {{
      position: fixed; top: 0; left: 0; right: 0; z-index: 200;
      height: 44px;
      display: flex; align-items: center; gap: 14px; padding: 0 20px;
      background: rgba(13,17,23,0.88);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
    }}
    #topbar h1 {{
      font-size: 0.9rem; font-weight: 600;
      color: var(--accent); letter-spacing: 0.02em;
    }}
    #topbar .sub {{ font-size: 0.75rem; color: var(--muted); }}
    #topbar .hint {{
      font-size: 0.75rem; color: var(--muted);
      margin-left: auto; opacity: 0.65;
    }}

    /* ── Graph fullscreen ── */
    #graph-wrap {{
      position: fixed; top: 44px; left: 0; right: 0; bottom: 0;
    }}
    #network-container {{ width: 100%; height: 100%; }}

    /* ── Slide overlay (slides in from right) ── */
    #slide-overlay {{
      position: fixed; top: 44px; right: 0; bottom: 0;
      width: 58%;
      background: var(--panel);
      border-left: 1px solid var(--border);
      display: flex; flex-direction: column;
      transform: translateX(102%);
      transition: transform 0.35s cubic-bezier(0.4, 0, 0.2, 1);
      z-index: 100;
    }}
    #slide-overlay.open {{
      transform: translateX(0);
      box-shadow: -10px 0 50px rgba(0,0,0,0.65);
    }}

    /* Overlay header */
    #overlay-header {{
      padding: 14px 22px 10px;
      border-bottom: 1px solid var(--border);
      display: flex; align-items: flex-start; gap: 12px;
      flex-shrink: 0;
    }}
    #overlay-header .info {{ flex: 1; min-width: 0; }}
    #concept-badge {{
      display: inline-block; font-size: 0.63rem; font-weight: 700;
      padding: 2px 9px; border-radius: 10px; letter-spacing: 0.05em;
      margin-bottom: 5px;
    }}
    .badge-core {{ background: var(--accent); color: #fff; }}
    .badge-ext  {{ background: var(--border); color: var(--muted); }}
    #overlay-title {{
      font-size: 1.15rem; font-weight: 700;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }}
    #overlay-deps {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 7px; }}
    .dep-chip {{
      font-size: 0.7rem; padding: 2px 10px;
      background: var(--bg); border: 1px solid var(--border);
      border-radius: 12px; cursor: pointer; color: var(--accent);
      transition: all 0.15s;
    }}
    .dep-chip:hover {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
    .close-btn {{
      flex-shrink: 0; align-self: flex-start;
      background: none; border: 1px solid var(--border);
      color: var(--muted); border-radius: 6px;
      padding: 4px 12px; cursor: pointer; font-size: 0.78rem;
      transition: all 0.15s;
    }}
    .close-btn:hover {{ border-color: var(--accent); color: var(--accent); }}

    /* ── Slide area ── */
    #slide-area {{
      flex: 1; display: flex; flex-direction: column;
      align-items: center; justify-content: center;
      padding: 22px 28px 14px; overflow: hidden;
    }}

    /* Slide card */
    #slide-card {{
      width: 100%; max-width: 660px;
      flex: 1; max-height: 400px;
      background: #111827;
      border: 1px solid var(--border);
      border-left: 4px solid var(--accent);
      border-radius: var(--r);
      padding: 26px 34px 20px;
      display: flex; flex-direction: column; gap: 12px;
      box-shadow: 0 6px 28px rgba(0,0,0,0.5);
      overflow: hidden;
    }}
    .slide-type {{
      font-size: 0.62rem; text-transform: uppercase;
      letter-spacing: 0.12em; color: var(--accent); font-weight: 700;
    }}
    #slide-title {{ font-size: 1.35rem; font-weight: 700; line-height: 1.2; }}
    #slide-bullets {{
      list-style: none; flex: 1;
      display: flex; flex-direction: column; gap: 9px;
    }}
    #slide-bullets li {{
      font-size: 0.9rem; line-height: 1.55;
      padding-left: 16px; position: relative; color: var(--text);
    }}
    #slide-bullets li::before {{
      content: '›'; position: absolute; left: 0;
      color: var(--accent); font-size: 1.05rem;
    }}
    #slide-note {{
      font-size: 0.71rem; font-style: italic; color: var(--muted);
      border-top: 1px solid var(--border); padding-top: 9px;
      line-height: 1.5;
    }}

    /* Nav row */
    #slide-nav {{
      display: flex; align-items: center; gap: 12px;
      margin-top: 12px; width: 100%; max-width: 660px;
    }}
    .nav-btn {{
      background: var(--bg); border: 1px solid var(--border);
      color: var(--text); border-radius: 8px;
      padding: 6px 18px; cursor: pointer; font-size: 0.82rem;
      transition: all 0.15s;
    }}
    .nav-btn:hover:not(:disabled) {{
      background: var(--accent); border-color: var(--accent); color: #fff;
    }}
    .nav-btn:disabled {{ opacity: 0.22; cursor: default; }}
    #slide-counter {{
      flex: 1; text-align: center; font-size: 0.78rem; color: var(--muted);
    }}

    /* Progress dots */
    #slide-dots {{ display: flex; gap: 5px; justify-content: center; margin-top: 8px; }}
    .dot {{
      width: 5px; height: 5px; border-radius: 50%;
      background: var(--border); cursor: pointer; transition: background 0.2s;
    }}
    .dot.active {{ background: var(--accent); }}

    /* Concept links inside slide text */
    .concept-link {{
      color: var(--accent); border-bottom: 1px dashed var(--accent);
      cursor: pointer; transition: color 0.15s;
    }}
    .concept-link:hover {{ color: var(--gold); border-color: var(--gold); }}

    ::-webkit-scrollbar {{ width: 5px; }}
    ::-webkit-scrollbar-track {{ background: transparent; }}
    ::-webkit-scrollbar-thumb {{ background: var(--border); border-radius: 3px; }}
  </style>
</head>

<body>

<!-- Topbar -->
<div id="topbar">
  <h1>{course_name}</h1>
  <span class="sub" id="integrity-display"></span>
  <span class="hint">Click a node to open its slides</span>
</div>

<!-- Fullscreen graph -->
<div id="graph-wrap">
  <div id="network-container"></div>
</div>

<!-- Slide overlay -->
<div id="slide-overlay">

  <div id="overlay-header">
    <div class="info">
      <span id="concept-badge"></span>
      <div id="overlay-title"></div>
      <div id="overlay-deps"></div>
    </div>
    <button class="close-btn" onclick="closeSlideover()">&#x2715; Close</button>
  </div>

  <div id="slide-area">
    <div id="slide-card">
      <div class="slide-type" id="slide-label"></div>
      <div id="slide-title"></div>
      <ul id="slide-bullets"></ul>
      <div id="slide-note"></div>
    </div>
    <div id="slide-nav">
      <button class="nav-btn" id="prev-btn" onclick="changeSlide(-1)">&larr; Prev</button>
      <span id="slide-counter"></span>
      <button class="nav-btn" id="next-btn" onclick="changeSlide(1)">Next &rarr;</button>
    </div>
    <div id="slide-dots"></div>
  </div>

</div>

<!-- Course data (baked in at generation time) -->
<script>
  window.COURSE_DATA = {data_json};
</script>

<!-- App logic -->
<script>
(function () {{
  "use strict";

  const data     = window.COURSE_DATA;
  const concepts = data.concept_tree.verified_concept_tree;
  const decks    = data.slide_decks;

  // Quick lookups
  const conceptById = {{}};
  const deckById    = {{}};
  concepts.forEach(c => conceptById[c.id] = c);
  decks.forEach(d    => deckById[d.concept_id] = d);

  // Integrity display
  document.getElementById('integrity-display').textContent =
    'Integrity: ' + (data.integrity_score * 100).toFixed(0) + '%';

  // ── Build Vis.js graph ───────────────────────────────────────────────────
  const visNodes = new vis.DataSet(concepts.map(c => ({{
    id:    c.id,
    label: c.name,
    color: {{
      background: c.is_core ? '#3d4a9e' : '#1e2540',
      border:     c.is_core ? '#7c83f5' : '#3a4470',
      highlight:  {{ background: '#f5a623', border: '#ffc55a' }},
      hover:      {{ background: '#565dc0', border: '#9098ff' }},
    }},
    font: {{
      color: '#dde3f0',
      size:  c.is_core ? 14 : 12,
      face:  'Segoe UI, system-ui, sans-serif',
    }},
    borderWidth:         c.is_core ? 2 : 1,
    borderWidthSelected: 3,
    shape:  'box',
    margin: {{ top: 8, bottom: 8, left: 14, right: 14 }},
  }})));

  const visEdges = new vis.DataSet([]);
  concepts.forEach(c => {{
    c.depends_on.forEach(depId => {{
      visEdges.add({{
        from:   depId,
        to:     c.id,
        arrows: {{ to: {{ enabled: true, scaleFactor: 0.65 }} }},
        color:  {{ color: '#2a3260', highlight: '#7c83f5', hover: '#565dc0' }},
        smooth: {{ type: 'cubicBezier', forceDirection: 'vertical', roundness: 0.4 }},
        width:  1,
      }});
    }});
  }});

  const network = new vis.Network(
    document.getElementById('network-container'),
    {{ nodes: visNodes, edges: visEdges }},
    {{
      layout: {{
        hierarchical: {{
          enabled:         true,
          direction:       'UD',        // top → down (dependencies are parents)
          sortMethod:      'directed',
          nodeSpacing:     150,
          levelSeparation: 110,
        }},
      }},
      physics:     {{ enabled: false }},    // static layout, no jiggling
      interaction: {{
        hover:        true,
        tooltipDelay: 150,
        zoomView:     true,
        dragView:     true,
      }},
    }}
  );

  // Give the container a moment to reach its real dimensions, then fit
  setTimeout(() => {{
    network.fit({{ animation: {{ duration: 700, easingFunction: 'easeInOutQuad' }} }});
  }}, 250);

  // Node click → open slide overlay
  network.on('click', params => {{
    if (params.nodes.length) openConcept(params.nodes[0]);
  }});

  // ── Slide state ──────────────────────────────────────────────────────────
  let currentSlides = [];
  let slideIndex    = 0;

  // ── openConcept ─────────────────────────────────────────────────────────
  // Exposed globally so linkified text links can call it too.
  window.loadConcept = openConcept;

  function openConcept(conceptId) {{
    const concept = conceptById[conceptId];
    const deck    = deckById[conceptId];
    if (!concept) return;

    // Highlight in graph
    network.selectNodes([conceptId]);

    // Header: badge + title
    const badge = document.getElementById('concept-badge');
    badge.textContent = concept.is_core ? 'Core' : 'Extended';
    badge.className   = concept.is_core ? 'badge-core' : 'badge-ext';

    document.getElementById('overlay-title').textContent = concept.name;

    // Dependency chips
    const depsEl = document.getElementById('overlay-deps');
    depsEl.innerHTML = '';
    (concept.depends_on || []).forEach(depId => {{
      const dep = conceptById[depId];
      if (!dep) return;
      const chip = document.createElement('span');
      chip.className   = 'dep-chip';
      chip.textContent = dep.name;
      chip.onclick     = () => openConcept(depId);
      depsEl.appendChild(chip);
    }});

    // Load slide deck for this concept
    currentSlides = (deck && deck.slides) ? deck.slides : [];
    slideIndex    = 0;
    renderSlide();

    // Slide overlay in
    document.getElementById('slide-overlay').classList.add('open');
  }}

  // ── closeSlideover ───────────────────────────────────────────────────────
  window.closeSlideover = function () {{
    document.getElementById('slide-overlay').classList.remove('open');
    network.unselectAll();
  }};

  // ── renderSlide ──────────────────────────────────────────────────────────
  function renderSlide() {{
    if (!currentSlides.length) return;
    const slide = currentSlides[slideIndex];
    const total = currentSlides.length;

    // Section label (e.g. WHY / CORE / VISUAL HOOK)
    document.getElementById('slide-label').textContent =
      (slide.section_type || '').replace(/_/g, ' ').toUpperCase();

    // Title and bullets
    document.getElementById('slide-title').innerHTML = slide.title || '';

    const ul = document.getElementById('slide-bullets');
    ul.innerHTML = '';
    (slide.body || []).forEach(line => {{
      const li = document.createElement('li');
      li.innerHTML = line;
      ul.appendChild(li);
    }});

    // Speaker note
    document.getElementById('slide-note').innerHTML = slide.speaker_note || '';

    // Counter + button states
    document.getElementById('slide-counter').textContent =
      (slideIndex + 1) + ' / ' + total;
    document.getElementById('prev-btn').disabled = (slideIndex === 0);
    document.getElementById('next-btn').disabled = (slideIndex === total - 1);

    // Progress dots (clickable)
    const dotsEl = document.getElementById('slide-dots');
    dotsEl.innerHTML = '';
    for (let i = 0; i < total; i++) {{
      const dot = document.createElement('div');
      dot.className = 'dot' + (i === slideIndex ? ' active' : '');
      // IIFE captures correct index value for each dot
      (function (idx) {{
        dot.onclick = () => {{ slideIndex = idx; renderSlide(); }};
      }})(i);
      dotsEl.appendChild(dot);
    }}
  }}

  // ── changeSlide (called by nav buttons) ─────────────────────────────────
  window.changeSlide = function (dir) {{
    const next = slideIndex + dir;
    if (next < 0 || next >= currentSlides.length) return;
    slideIndex = next;
    renderSlide();
  }};

  // ── Keyboard shortcuts ───────────────────────────────────────────────────
  document.addEventListener('keydown', e => {{
    if (e.key === 'ArrowRight') changeSlide(1);
    if (e.key === 'ArrowLeft')  changeSlide(-1);
    if (e.key === 'Escape')     closeSlideover();
  }});

}})();
</script>

</body>
</html>
"""


# ── Main generator function ───────────────────────────────────────────────────

def generate_viewer(result_json_path: str, output_html_path: str) -> None:
    """
    Read the pipeline's result JSON and write a self-contained HTML viewer.

    Parameters
    ----------
    result_json_path : str
        Path to the *_result.json produced by the flow.
    output_html_path : str
        Destination for the generated HTML file.
    """
    result_json_path = Path(result_json_path)
    output_html_path = Path(output_html_path)

    with open(result_json_path, encoding="utf-8") as f:
        data = json.load(f)

    all_concepts = data["concept_tree"]["verified_concept_tree"]

    # Linkify slide text so concept names become in-text clickable links
    data["slide_decks"] = _linkify_slides(data["slide_decks"], all_concepts)

    # Fetch Vis.js once and embed it inline — HTML is fully self-contained
    visjs_src = _fetch_visjs()

    # Serialize data and escape "</" so the browser HTML parser never sees
    # a closing </script> tag inside the data block (would crash the page).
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
