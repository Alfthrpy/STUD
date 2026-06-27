"""Reference text cleanup for ROUGE-external evaluation (Option B).

Pipeline:
  1. Fix hyphenation breaks: 'cara-\\nnya' -> 'caranya'
  2. Rejoin soft-wrapped sentences within paragraphs (separator = blank line)
  3. Drop paragraphs that look like:
       - standalone page numbers
       - chapter/section headers ('Bab N', 'Bagian I', 'N.N Title')
       - exercise markers ('? N.N-N', 'Latihan N.N')
       - figure/table captions ('Gambar N.N ...', 'Tabel N.N ...')
       - pseudocode lines (line-numbered, heavy uppercase identifiers,
         A[i] / DECREASE-KEY / EXTRACT-MIN-style tokens)
       - very short fragments (< 3 words)
  4. Cut off appendix / index / bibliography sections
  5. Strip stray '?' characters (residue of broken Unicode math symbols)
  6. Strip inline page references ('hal. NNN', '(hal. NNN)')
  7. Collapse whitespace

This produces a Bahasa-Indonesia prose corpus suitable for ROUGE-external
comparison against generated slide text without pseudocode / exercise /
math-symbol noise dominating the n-gram space.

Usage:
    python scripts/clean_reference_text.py \\
        --input  "references/IntroductiontoAlgorithms(indo_lang).txt" \\
        --output "references/IntroductiontoAlgorithms(indo_lang).cleaned.txt"
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path


# ── Cleanup primitives ─────────────────────────────────────────────────

_HYPHEN_BREAK_RE = re.compile(r"-\n(?=[a-zàáâäãåąčćęèéêëėįìíîïłńòóôöõøùúûüųūÿýżźńç])")
_MULTI_BLANK_RE = re.compile(r"\n{3,}")
_INLINE_PAGE_REF_RE = re.compile(
    r"\s*\(?\s*hal(?:aman)?\.?\s+\d+\s*\)?", re.IGNORECASE
)
_QUESTION_MARK_NOISE_RE = re.compile(r"(?<=[\s\d])\s*\?\s*(?=[\s\d])")


def fix_hyphenation(text: str) -> str:
    """Join words that were split across a line by the PDF extractor."""
    return _HYPHEN_BREAK_RE.sub("", text)


def rejoin_softwrap_paragraphs(text: str) -> list[str]:
    """Split on blank line, then rejoin lines within each paragraph.

    Within a paragraph we rejoin all lines into a single space-separated
    string — preserving punctuation but collapsing the soft-wrap layout
    that the PDF extractor preserved.
    """
    text = _MULTI_BLANK_RE.sub("\n\n", text)
    raw_paragraphs = text.split("\n\n")
    out: list[str] = []
    for para in raw_paragraphs:
        joined = " ".join(line.strip() for line in para.splitlines() if line.strip())
        joined = re.sub(r"\s{2,}", " ", joined).strip()
        if joined:
            out.append(joined)
    return out


# ── Paragraph filters ──────────────────────────────────────────────────

_PAGE_NUM_RE = re.compile(r"^\d{1,4}$")
_CHAPTER_HEADER_RE = re.compile(
    r"^(?:Bab|Bagian|Chapter|Part|Lampiran)\s+[IVXLCDM\d]+(?:\s|$)",
    re.IGNORECASE,
)
_SECTION_NUM_RE = re.compile(r"^\d{1,2}\.\d{1,2}(?:\.\d{1,2})?\s+\S")
_EXERCISE_RE = re.compile(
    r"^(?:\?\s*)?(?:Latihan|Exercise)\b|^\?\s*\d+\.\d+",
    re.IGNORECASE,
)
_FIGURE_CAPTION_RE = re.compile(
    r"^(?:Gambar|Tabel|Figure|Table)\s+\d+\.\d+\b",
    re.IGNORECASE,
)
# Pseudocode-looking: line starts with a digit (line number) followed by
# whitespace, then heavy ASCII tokens that contain uppercase identifiers,
# brackets, equals etc. Also fully-uppercase Pascal-style identifier line.
_PSEUDOCODE_START_RE = re.compile(
    r"^\d{1,3}\s+(?=.*(?:[A-Z]{3,}-?[A-Z]+|[A-Z]+\([A-Za-z0-9, ]+\)|\[[A-Za-z0-9]+\]))"
)
_ALL_CAPS_TOKEN_RE = re.compile(r"\b[A-Z]{3,}(?:-[A-Z]+)*\b")


def is_page_number(p: str) -> bool:
    return bool(_PAGE_NUM_RE.match(p))


def is_chapter_header(p: str) -> bool:
    if _CHAPTER_HEADER_RE.match(p):
        # 4+ words = probably real prose ('Bagian ini akan…')
        return len(p.split()) <= 12
    return False


def is_section_header(p: str) -> bool:
    return bool(_SECTION_NUM_RE.match(p)) and len(p.split()) <= 14


def is_exercise(p: str) -> bool:
    return bool(_EXERCISE_RE.match(p))


def is_figure_caption(p: str) -> bool:
    return bool(_FIGURE_CAPTION_RE.match(p))


def is_pseudocode(p: str) -> bool:
    if _PSEUDOCODE_START_RE.match(p):
        return True
    # Otherwise: count ALL-CAPS identifier density
    tokens = p.split()
    if len(tokens) < 4:
        return False
    caps_hits = len(_ALL_CAPS_TOKEN_RE.findall(p))
    return caps_hits / max(1, len(tokens)) > 0.30


def is_short_fragment(p: str) -> bool:
    return len(p.split()) < 3


# ── Cutoff (drop appendix / bibliography / index tail) ─────────────────

_APPENDIX_MARKER_RE = re.compile(
    r"^(?:Lampiran\s+[A-Z]\b|Daftar\s+Pustaka|Bibliografi|Indeks)",
    re.IGNORECASE,
)


def find_cutoff_index(paragraphs: list[str]) -> int | None:
    """Return the first index whose paragraph looks like an appendix or
    bibliography header. Everything from that index onward is dropped.
    Only matches at the start of paragraph and only if the paragraph is
    short (so we don't mistakenly cut at a content paragraph that mentions
    'Lampiran' in the middle)."""
    for i, p in enumerate(paragraphs):
        if _APPENDIX_MARKER_RE.match(p) and len(p.split()) <= 8:
            return i
    return None


# ── Pipeline ───────────────────────────────────────────────────────────

def clean(text: str) -> tuple[str, dict[str, int]]:
    stats: dict[str, int] = {
        "paragraphs_in": 0,
        "dropped_page_number": 0,
        "dropped_chapter_header": 0,
        "dropped_section_header": 0,
        "dropped_exercise": 0,
        "dropped_figure_caption": 0,
        "dropped_pseudocode": 0,
        "dropped_short_fragment": 0,
        "dropped_after_appendix": 0,
        "paragraphs_out": 0,
        "words_in": 0,
        "words_out": 0,
    }
    stats["words_in"] = len(text.split())

    text = fix_hyphenation(text)
    paragraphs = rejoin_softwrap_paragraphs(text)
    stats["paragraphs_in"] = len(paragraphs)

    cutoff = find_cutoff_index(paragraphs)
    if cutoff is not None:
        stats["dropped_after_appendix"] = len(paragraphs) - cutoff
        paragraphs = paragraphs[:cutoff]

    kept: list[str] = []
    for p in paragraphs:
        if is_page_number(p):
            stats["dropped_page_number"] += 1
            continue
        if is_chapter_header(p):
            stats["dropped_chapter_header"] += 1
            continue
        if is_section_header(p):
            stats["dropped_section_header"] += 1
            continue
        if is_exercise(p):
            stats["dropped_exercise"] += 1
            continue
        if is_figure_caption(p):
            stats["dropped_figure_caption"] += 1
            continue
        if is_pseudocode(p):
            stats["dropped_pseudocode"] += 1
            continue
        if is_short_fragment(p):
            stats["dropped_short_fragment"] += 1
            continue

        # Strip inline page references and stray broken-symbol markers
        p = _INLINE_PAGE_REF_RE.sub("", p)
        p = _QUESTION_MARK_NOISE_RE.sub(" ", p)
        p = re.sub(r"\s{2,}", " ", p).strip()
        if p:
            kept.append(p)

    stats["paragraphs_out"] = len(kept)
    output = "\n\n".join(kept) + "\n"
    stats["words_out"] = len(output.split())
    return output, stats


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--input", required=True, help="Path to raw reference .txt")
    p.add_argument("--output", required=True, help="Path to write cleaned .txt")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    src = Path(args.input)
    dst = Path(args.output)
    print(f"[clean] Reading {src} ...")
    raw = src.read_text(encoding="utf-8")

    print("[clean] Running content filter ...")
    cleaned, stats = clean(raw)

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(cleaned, encoding="utf-8")

    print("\n=== Cleanup statistics ===")
    width = max(len(k) for k in stats)
    for k, v in stats.items():
        print(f"  {k:<{width}} : {v:>9,}")
    retained_pct = stats["words_out"] / max(1, stats["words_in"]) * 100
    print(f"\n  Words retained         : {retained_pct:>9.1f}%")
    print(f"\n[clean] Wrote {dst} ({dst.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
