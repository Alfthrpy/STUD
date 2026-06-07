"""
toc_tool.py - deterministic Table of Contents utility.

This module intentionally does not expose a CrewAI tool. Decomposition gets the
full reference TOC as preprocessing context so breadth is not narrowed by an
LLM-chosen keyword search.
"""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

REFERENCES_DIR = Path(__file__).parents[3] / "references"
DEFAULT_SKIP_TITLES = {
    "about",
    "acknowledgment",
    "acknowledgement",
    "appendix",
    "bibliography",
    "contents",
    "copyright",
    "index",
    "preface",
}


def _is_boilerplate(title: str) -> bool:
    normalized = title.strip().lower()
    if not normalized:
        return True
    return (
        normalized in DEFAULT_SKIP_TITLES
        or normalized.startswith("appendix")
        or normalized.startswith("index")
    )


def _format_toc_entry(level: int, title: str, page: int) -> str:
    indent = "  " * max(level - 1, 0)
    return f"{indent}- {title} (page {page})"


def read_pdf_toc(pdf_path: Path, max_depth: int = 3) -> list[tuple[int, str, int]]:
    """Read digital bookmarks from one PDF and keep entries up to max_depth."""
    with fitz.open(str(pdf_path)) as doc:
        toc = doc.get_toc()

    entries: list[tuple[int, str, int]] = []
    for level, title, page in toc:
        if level > max_depth or _is_boilerplate(title):
            continue
        entries.append((level, title.strip(), page))
    return entries


def build_reference_toc(
    references_dir: Path | str = REFERENCES_DIR,
    max_depth: int = 3,
    max_entries_per_pdf: int = 120,
) -> str:
    """
    Build a compact full TOC from all PDFs in references_dir.

    max_depth controls chapter granularity:
    - 1: chapters only
    - 2: chapters + subchapters
    - 3: chapters + subchapters + sub-subchapters
    """
    references_path = Path(references_dir)
    if not references_path.exists():
        return f"[ERROR] references directory not found: {references_path}"

    pdf_files = sorted(references_path.glob("*.pdf"))
    if not pdf_files:
        return f"[ERROR] no PDF files found in: {references_path}"

    sections: list[str] = [
        "# Reference Textbook Table of Contents",
        "",
        f"Max depth: {max_depth}",
        f"Max entries per PDF: {max_entries_per_pdf}",
        "",
    ]

    for pdf_path in pdf_files:
        sections.append(f"## {pdf_path.name}")
        try:
            entries = read_pdf_toc(pdf_path, max_depth=max_depth)
        except Exception as exc:
            sections.append(f"[ERROR] Failed to read TOC: {exc}")
            sections.append("")
            continue

        if not entries:
            sections.append("[WARN] No digital TOC/bookmarks found.")
            sections.append("")
            continue

        shown_entries = entries[:max_entries_per_pdf]
        sections.extend(_format_toc_entry(level, title, page) for level, title, page in shown_entries)
        if len(entries) > max_entries_per_pdf:
            sections.append(f"... truncated {len(entries) - max_entries_per_pdf} entries")
        sections.append("")

    return "\n".join(sections).strip() + "\n"


def write_reference_toc(
    output_path: Path | str,
    references_dir: Path | str = REFERENCES_DIR,
    max_depth: int = 3,
    max_entries_per_pdf: int = 120,
) -> str:
    """Build and persist the compact full TOC, returning the same text."""
    toc_text = build_reference_toc(
        references_dir=references_dir,
        max_depth=max_depth,
        max_entries_per_pdf=max_entries_per_pdf,
    )
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(toc_text, encoding="utf-8")
    return toc_text
