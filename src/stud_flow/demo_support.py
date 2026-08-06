"""
Pure helpers for the Streamlit demo wrapper (`app.py`).

Everything here is deliberately free of Streamlit / subprocess / UI side effects so
it can be unit-tested in isolation (see tests/test_demo_support.py). The Streamlit
app composes these with the actual process handling and rendering.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

# ── Course input defaults ──────────────────────────────────────────────
# These mirror the sample course previously hardcoded in main.kickoff().
DEFAULT_COURSE_NAME = "Algoritma dan Struktur Data"
DEFAULT_COURSE_DESCRIPTION = (
    "Mata kuliah fondasi ilmu komputer yang membahas bagaimana data disimpan, "
    "diorganisir, dan diproses secara efisien. Mencakup struktur data seperti "
    "array, linked list, stack, queue, tree, graph, serta algoritma pencarian "
    "dan pengurutan beserta analisis kompleksitasnya."
)

# Suffix conventions produced by main.save_output() / exporter.generate_viewer().
RESULT_SUFFIX = "_result.json"
HTML_SUFFIX = "_interactive.html"
# Produced on-demand by pdf_exporter.generate_pdf() (not automatically at pipeline end).
PDF_SUFFIX = "_report.pdf"


def resolve_course_inputs(env: Mapping[str, str]) -> tuple[str, str]:
    """Resolve (course_name, course_description) from an environment mapping.

    Reads COURSE_NAME / COURSE_DESCRIPTION when present and non-blank, otherwise
    falls back to the built-in defaults. Shared by main.kickoff() and app.py so
    the CLI and the wrapper stay in sync.
    """
    name = (env.get("COURSE_NAME") or "").strip() or DEFAULT_COURSE_NAME
    description = (env.get("COURSE_DESCRIPTION") or "").strip() or DEFAULT_COURSE_DESCRIPTION
    return name, description


def build_run_env(
    base_env: Mapping[str, str],
    course_name: str,
    course_description: str,
    max_concepts: Optional[int] = None,
    run_output_dir: Optional[str] = None,
) -> dict[str, str]:
    """Build the environment dict for the `kickoff` subprocess.

    Starts from a copy of base_env (so API keys etc. are inherited) and injects
    the course inputs. MAX_CONCEPTS is only set when provided, enabling a fast
    smoke run (e.g. 1 concept) without waiting for the full pipeline.
    RUN_OUTPUT_DIR, when set, makes the pipeline write its results into a
    dedicated per-run folder instead of the shared `output/`.
    """
    env = dict(base_env)
    env["COURSE_NAME"] = course_name
    env["COURSE_DESCRIPTION"] = course_description
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    if max_concepts is not None:
        env["MAX_CONCEPTS"] = str(max_concepts)
    if run_output_dir is not None:
        env["RUN_OUTPUT_DIR"] = str(run_output_dir)
    return env


def next_run_dir(runs_dir: Path | str) -> Path:
    """Return the next `run-N` subfolder path under `runs_dir` (does not create it)."""
    runs_dir = Path(runs_dir)
    max_n = 0
    if runs_dir.is_dir():
        for p in runs_dir.iterdir():
            m = re.fullmatch(r"run-(\d+)", p.name)
            if m and p.is_dir():
                max_n = max(max_n, int(m.group(1)))
    return runs_dir / f"run-{max_n + 1}"


def log_path_for(timestamp: str, output_dir: Path | str = "output") -> Path:
    """Return the log file path for a run started at `timestamp`."""
    return Path(output_dir) / "log" / f"pipeline_run_{timestamp}.log"


def interactive_html_for(result_json_path: Path | str) -> Optional[Path]:
    """Map a `*_result.json` path to its sibling `*_interactive.html`, if it exists."""
    result_path = Path(result_json_path)
    name = result_path.name
    if not name.endswith(RESULT_SUFFIX):
        return None
    html_path = result_path.with_name(name[: -len(RESULT_SUFFIX)] + HTML_SUFFIX)
    return html_path if html_path.exists() else None


def pdf_export_for(result_json_path: Path | str) -> Optional[Path]:
    """Map a `*_result.json` path to its sibling `*_report.pdf`, if it exists.

    Unlike the HTML viewer, the PDF is generated on demand (via pdf_exporter.generate_pdf),
    not automatically at pipeline end — this is a lookup for an already-cached export.
    """
    result_path = Path(result_json_path)
    name = result_path.name
    if not name.endswith(RESULT_SUFFIX):
        return None
    pdf_path = result_path.with_name(name[: -len(RESULT_SUFFIX)] + PDF_SUFFIX)
    return pdf_path if pdf_path.exists() else None


_RUN_NAME_RE = re.compile(r"run-\d+")


@dataclass(frozen=True)
class RunInfo:
    """A discovered pipeline result on disk."""

    result_path: Path
    html_path: Optional[Path]
    course_name: str
    architecture_name: str
    mtime: float
    run_name: str = ""

    @property
    def label(self) -> str:
        """Dropdown label — the real result filename, prefixed by run folder if any."""
        name = self.result_path.name
        if self.run_name and _RUN_NAME_RE.fullmatch(self.run_name):
            return f"{self.run_name}/{name}"
        return name


def _read_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def discover_results(output_dir: Path | str = "output") -> list[RunInfo]:
    """Recursively scan `output_dir` for `*_result.json` files, newest first.

    Recursion lets it find results tucked inside per-run folders (runs/run-N/).
    Robust to missing/corrupt files: a run with unreadable JSON still appears,
    just with fallback labels derived from the filename.
    """
    out = Path(output_dir)
    if not out.is_dir():
        return []

    runs: list[RunInfo] = []
    for result_path in out.rglob(f"*{RESULT_SUFFIX}"):
        data = _read_json(result_path)
        meta = data.get("ablation_metadata") or {}
        stem = result_path.name[: -len(RESULT_SUFFIX)]
        course_name = data.get("course_name") or stem
        architecture_name = meta.get("architecture_name") or ""
        runs.append(
            RunInfo(
                result_path=result_path,
                html_path=interactive_html_for(result_path),
                course_name=course_name,
                architecture_name=architecture_name,
                mtime=result_path.stat().st_mtime,
                run_name=result_path.parent.name,
            )
        )

    runs.sort(key=lambda r: r.mtime, reverse=True)
    return runs


def load_run_metrics(result_json_path: Path | str) -> dict:
    """Extract a flat, display-ready metrics dict from a result JSON.

    Safe on partial/missing data — every field falls back to a sensible default,
    computing from the raw payload when `ablation_metadata` is absent.
    """
    data = _read_json(Path(result_json_path))
    meta = data.get("ablation_metadata") or {}

    concept_tree = (data.get("concept_tree") or {}).get("verified_concept_tree") or []
    slide_decks = data.get("slide_decks") or []
    glossary_entries = (data.get("glossary") or {}).get("entries") or []

    concepts = meta.get("concepts_processed")
    if concepts is None:
        concepts = len(concept_tree)

    slides = meta.get("slides_generated")
    if slides is None:
        slides = sum(int(d.get("total_slides") or 0) for d in slide_decks)

    glossary_terms = meta.get("glossary_terms")
    if glossary_terms is None:
        glossary_terms = len(glossary_entries)

    return {
        "course_name": data.get("course_name") or "",
        "architecture_name": meta.get("architecture_name") or "",
        "agent_count": meta.get("agent_count"),
        "task_count": meta.get("task_count"),
        "concepts": int(concepts),
        "slides": int(slides),
        "glossary_terms": int(glossary_terms),
        "total_tokens": int(meta.get("total_tokens") or 0),
        "latency_total_seconds": float(meta.get("latency_total_seconds") or 0.0),
    }


# ── Friendly log presentation ──────────────────────────────────────────
# The raw pipeline stdout is noisy (model downloads, HF/transformers warnings,
# tqdm progress bars, framework event chatter). For the demo we hide that and
# keep only the lines that narrate what the system is actually doing.

_NOISE_SUBSTRINGS = (
    "CrewAIEventsBus",
    "Sync handler error",
    "FutureWarning",
    "DeprecationWarning",
    "warnings.warn",
    "modeling_attn_mask_utils",
    "use_return_dict",
    "[transformers]",
    "HF_TOKEN",
    "unauthenticated requests to the HF Hub",
    "Default prompt name is set",
    "it/s]",  # tqdm progress bars
    "IR tool cooldown",  # throttle chatter
    "errors.pydantic.dev",  # pydantic validation traceback noise
    "For further information visit",
    "Input should be a valid",
)
_NOISE_PREFIXES = ("Loading weights", "Fetching ")
# A line made only of separators / box-drawing / whitespace carries no info.
_DECORATION_RE = re.compile(r"^[\s=+\-|#_.]*$")
_CONCEPT_RE = re.compile(r"\[(\d+)/(\d+)\]")

# CrewAI (verbose=True) prints "rich" boxes (┌─│└…) that dump entire agent
# prompts — including the full textbook TOC — making the log huge. We condense
# each box down to its title plus a few key fields and drop the bulk.
_BOX_CHARS = "─│┌┐└┘├┤┬┴┼╭╮╰╯━┃┏┓┗┛┣┫┳┻╋═║╔╗╚╝╠╣╦╩╬▏▎▍▌▋▊▉█"
_BOX_TRANS = str.maketrans("", "", _BOX_CHARS)
_BOX_KEEP_FIELDS = ("Name:", "Method:", "Status:", "Agent:", "Assigned", "Tool")
_BOX_TITLE_DROP = ("Update Available",)

# Emoji / pictographs / dingbats + variation selector. Deliberately excludes
# arrows (-> U+2192, U+21AA) which carry meaning in the pipeline's own output.
_EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF☀-➿️]\s?")


def _strip_emoji(text: str) -> str:
    return _EMOJI_RE.sub("", text)


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _condense_box_line(line: str) -> Optional[str]:
    """Condense one CrewAI rich-box line, or return None to drop it.

    - border row with an embedded title → the title (e.g. "📋 Task Started")
    - content row with a whitelisted field → "  Name: …" (indented)
    - everything else (prompt dump, IDs, blank frame) → dropped
    """
    stripped = line.translate(_BOX_TRANS).strip()
    if not stripped or any(d in stripped for d in _BOX_TITLE_DROP):
        return None
    if "│" in line:  # content row inside the box
        return f"  {stripped}" if stripped.startswith(_BOX_KEEP_FIELDS) else None
    return stripped  # border row → keep the embedded title


def clean_log_lines(raw_lines: list[str]) -> list[str]:
    """Filter raw stdout into the human-meaningful pipeline narration.

    Condenses CrewAI verbose boxes, drops framework warnings / model-loading
    chatter / tqdm bars, and collapses runs of separator/blank lines.
    """
    out: list[str] = []
    prev_blank = False
    for raw in raw_lines:
        line = raw.split("\r")[-1].rstrip()  # keep last state of tqdm-style lines
        if any(c in _BOX_CHARS for c in line):
            condensed = _condense_box_line(line)
            if condensed is not None:
                out.append(condensed)
                prev_blank = False
            continue
        if any(s in line for s in _NOISE_SUBSTRINGS):
            continue
        if any(line.lstrip().startswith(p) for p in _NOISE_PREFIXES):
            continue
        if _DECORATION_RE.match(line):
            if out and not prev_blank:
                out.append("")
                prev_blank = True
            continue
        out.append(line)
        prev_blank = False
    out = [_strip_emoji(l) for l in out]
    while out and out[-1] == "":
        out.pop()
    return out


def current_activity(clean_lines: list[str]) -> str:
    """A short, non-technical phrase describing what the pipeline is doing now."""
    joined = "\n".join(clean_lines)
    if "OUTPUT SAVED" in joined:
        return "Selesai — output tersimpan"
    for line in reversed(clean_lines):
        m = _CONCEPT_RE.search(line)
        if m:
            return f"Fase 2 — Menyusun slide (konsep {m.group(1)}/{m.group(2)})"
    if "PHASE 2" in joined:
        return "Fase 2 — Menyusun & mengaudit slide"
    if "PHASE 1.5" in joined or "gateway" in joined.lower():
        return "Menyiapkan materi pengantar"
    if "Concept tree ready" in joined:
        return "Fase 1 selesai — pohon konsep siap"
    if "PHASE 1" in joined or "Decomposing" in joined:
        return "Fase 1 — Dekomposisi konsep dari referensi"
    if "IR index" in joined or "Preparing IR" in joined:
        return "Menyiapkan indeks referensi (RAG)"
    return "Memproses…" if clean_lines else "Memulai…"


# ── Classified event feed ──────────────────────────────────────────────
# Parse the raw log into typed events so the UI can render a colour-coded feed
# (task / agent / tool / ok / retry / concept / output / info). Output-bearing
# CrewAI boxes (tool results, agent final answers) keep their body as `detail`
# so the UI can offer click-to-expand — prompts are deliberately NOT kept.

@dataclass(frozen=True)
class LogEvent:
    kind: str  # task | agent | tool | ok | retry | concept | phase | output | info
    text: str
    detail: tuple[str, ...] = ()  # output body, shown on click (empty = no detail)


_EVENT_FIELD_PREFIXES = (
    "Name:", "Agent:", "Method:", "Status:", "ID:", "Assigned",
    "Tool:", "Output:", "Task:", "Final Answer", "Args:",
)
# Bookkeeping fragments that can leak out of a broken box → dropped from the feed.
_LINE_DROP = {
    "crew completion", "crew completed", "crew execution started",
    "task completed", "task completion", "task started", "agent started",
    "agent final answer", "flow method completed", "flow method running",
    "flow finished", "tool completed", "tool execution completed",
}


def _event_kind(text: str) -> str:
    low = text.lower()
    if text.startswith("PHASE"):
        return "phase"
    if "retry" in low or "retries" in low:
        return "retry"
    if text.lstrip().startswith("Tool"):
        return "tool"
    if any(k in low for k in ("approved", "ready", "output saved", "done", "complete")):
        return "ok"
    if "generat" in low:  # "Generating slide content…"
        return "task"
    if _CONCEPT_RE.search(text):  # a bare "[i/total] name" concept header
        return "concept"
    return "info"


def _strip_box(line: str) -> str:
    return line.translate(_BOX_TRANS).strip()


def _is_box_top(line: str) -> bool:
    s = line.rstrip()
    return ("┌" in s or "╭" in s) or (("─" in s) and s.endswith(("┐", "╮")))


def _is_box_bottom(line: str) -> bool:
    return any(c in line for c in "└┘╰╯")


def _iter_blocks(raw_lines: list[str]):
    """Yield ("line", text) for plain lines and ("box", [lines]) for CrewAI boxes.

    A box runs from a top-border line (has a top corner or a title rule ending
    in ┐/╮) to the next bottom-border line. Lone box-drawing lines that aren't
    real boxes (e.g. the "── [i/total] name ──" concept separator) stay lines.
    """
    i, n = 0, len(raw_lines)
    while i < n:
        line = raw_lines[i].split("\r")[-1].rstrip()
        if _is_box_top(line):
            block = [line]
            i += 1
            while i < n:
                cur = raw_lines[i].split("\r")[-1].rstrip()
                if not any(c in _BOX_CHARS for c in cur):
                    break  # plain line → box ended (unterminated); leave it be
                block.append(cur)
                i += 1
                if _is_box_bottom(cur):
                    break
            yield "box", block
        else:
            yield "line", line
            i += 1


def _split_items(para: str) -> list[str]:
    """Break a structured repr (e.g. 'x=[Foo(...), Foo(...)]') into one line per
    item so agent-answer dumps are readable instead of a single wall."""
    return re.split(r"(?<=\)),\s+(?=[A-Za-z_]\w*\()", para)


def _reflow(lines: list[str]) -> tuple[str, ...]:
    """Undo the box's hard ~73-char wrapping: merge wrapped fragments back into
    paragraphs (blank lines and `[n]` chunk markers start a new paragraph)."""
    paras: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            paras.extend(_split_items(" ".join(buf)))
            buf.clear()

    for line in lines:
        s = line.strip()
        if not s:
            flush()
        elif re.match(r"\[\d", s):  # a "[1] Skor…" chunk header starts a paragraph
            flush()
            buf.append(s)
        else:
            buf.append(s)
    flush()
    return tuple(paras)


def _box_output(content_all: list[str], key: str) -> tuple[str, ...]:
    """Reflow a box body from the `key:` field onward (e.g. 'Output')."""
    for idx, c in enumerate(content_all):
        if c.strip().startswith(key):
            first = c.split(":", 1)[1].strip() if ":" in c else ""
            body = ([first] if first else []) + content_all[idx + 1:]
            return _reflow(body)
    return ()


def _event_from_box(block: list[str]) -> Optional[LogEvent]:
    """Turn one CrewAI box into an event, keeping output bodies (not prompts)."""
    inners = [_strip_box(_strip_ansi(l)) for l in block]
    title = next((x for x in inners if x), "")
    low = title.lower()

    # A single bordered line with no side rails (e.g. the concept separator, or
    # a stray print that caught a box char) → classify it like a normal line.
    if not any("│" in l for l in block):
        if len(block) == 1:
            text = _strip_emoji(title)
            return LogEvent(_event_kind(text), text)
        return None

    # Content rows, keeping blanks so paragraph structure survives for outputs.
    content_all = [x for x, raw in zip(inners, block) if "│" in raw]
    fields: dict[str, str] = {}
    for c in content_all:
        if c and ":" in c:
            k, v = c.split(":", 1)
            fields.setdefault(k.strip(), v.strip())

    if "update available" in low:
        return None
    if "tool execution completed" in low:
        return LogEvent("tool", fields.get("Tool", "tool"), _box_output(content_all, "Output"))
    if "agent final answer" in low:
        return LogEvent("output", "Jawaban agen", _box_output(content_all, "Final Answer"))
    if "llm error" in low:
        return LogEvent("retry", "LLM Error", _reflow(content_all))
    if "task started" in low:
        return LogEvent("task", fields.get("Name", "task"))
    if "agent started" in low:
        return LogEvent("agent", fields.get("Agent", "agent"))
    # tool-started (prompt/args), task-completion, crew/flow bookkeeping → drop
    return None


def parse_events(raw_lines: list[str]) -> list[LogEvent]:
    """Parse raw stdout into typed events (block-aware, with output detail)."""
    events: list[LogEvent] = []
    skipping = False  # inside the tool's own coloured result dump (dup of the box)
    for kind, payload in _iter_blocks(raw_lines):
        if kind == "box":
            ev = _event_from_box(payload)
            if ev is not None:
                events.append(ev)
            continue
        line = payload
        if skipping:
            if "\x1b[0m" in line:
                skipping = False
            continue
        if "executed with result" in line:
            skipping = "\x1b[0m" not in line
            continue
        line = _strip_ansi(line)
        if any(s in line for s in _NOISE_SUBSTRINGS):
            continue
        if any(line.lstrip().startswith(p) for p in _NOISE_PREFIXES):
            continue
        if _DECORATION_RE.match(line):  # pure ASCII rule (====, ----)
            continue
        # _strip_box handles a concept separator that reaches this path.
        text = _strip_emoji(_strip_box(line)).strip()
        low_text = text.lower()
        if not text or any(low_text.startswith(p) for p in _LINE_DROP) or text.startswith(_EVENT_FIELD_PREFIXES):
            continue
        events.append(LogEvent(_event_kind(text), text))
    return events


def _phase_title(text: str) -> Optional[str]:
    u = text.upper()
    if "PHASE 1.5" in u:
        return "Fase 1.5 — Materi pengantar"
    if "PHASE 1" in u:
        return "Fase 1 — Dekomposisi konsep"
    if "PHASE 2" in u:
        return "Fase 2 — Penyusunan slide"
    if "PHASE 3" in u or "OUTPUT SAVED" in u:
        return "Output tersimpan"
    return None


@dataclass(frozen=True)
class FeedRow:
    kind: str
    text: str
    count: int = 1              # consecutive identical events collapsed into ×count
    indent: bool = False        # True → nested under a concept header
    detail: tuple[str, ...] = ()  # output body for click-to-expand


def group_log_events(events: list[LogEvent]) -> list[FeedRow]:
    """Nest events under their concept header and collapse identical runs.

    Events carrying `detail` (outputs) are never collapsed — each is unique.
    """
    rows: list[FeedRow] = []
    under_concept = False
    for ev in events:
        if ev.kind == "phase":
            continue
        if ev.kind == "concept":
            under_concept = True
            indent = False
        else:
            indent = under_concept
        prev = rows[-1] if rows else None
        if (prev and not prev.detail and not ev.detail
                and prev.kind == ev.kind and prev.text == ev.text and prev.indent == indent):
            rows[-1] = FeedRow(ev.kind, ev.text, prev.count + 1, indent)
        else:
            rows.append(FeedRow(ev.kind, ev.text, 1, indent, ev.detail))
    return rows


def feed_sections(raw_lines: list[str]) -> list[tuple[str, list[FeedRow]]]:
    """Full feed pipeline: parse → split into phases → group into compact rows."""
    sections: list[list] = [["Persiapan", []]]
    for ev in parse_events(raw_lines):
        title = _phase_title(ev.text)
        if title and title != sections[-1][0]:
            sections.append([title, []])
        if ev.kind == "phase":
            continue  # header line — the section title already shows it
        sections[-1][1].append(ev)
    result: list[tuple[str, list[FeedRow]]] = []
    for title, evs in sections:
        rows = group_log_events(evs)
        if rows:
            result.append((title, rows))
    return result
