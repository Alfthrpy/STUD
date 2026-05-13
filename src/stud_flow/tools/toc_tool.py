"""
toc_tool.py — Table of Contents Search Tool
============================================
This tool reads the Table of Contents (TOC) from PDF reference books using PyMuPDF.
It is designed for the Decomposition/Planning Crew to ensure that the sequence of materials 
strictly follows the original pedagogical structure of the textbook, rather than an AI-hallucinated structure.

How it works:
  - Reads the built-in TOC metadata (bookmarks/outline) of the PDF via fitz.get_toc().
  - Filters entries relevant to the provided keyword.
  - Automatically includes sub-chapters under the matched entries for context.

Notes:
  - This tool only works on PDFs with digital bookmarks (not flat scanned images).
  - For detailed content extraction (reading paragraphs/text), use the RAGSearchTool, NOT this tool.
"""

from pathlib import Path
from typing import Type

import fitz  # PyMuPDF
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# ─── Configuration ────────────────────────────────────────────────────────────
_REFERENCES_DIR = Path(__file__).parents[3] / "references"


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _format_toc_entry(level: int, title: str, page: int, is_match: bool) -> str:
    indent = "  " * (level - 1)
    marker = "▶" if is_match else "◦"
    return f"{indent}{marker} {title} (page {page})"


def _search_toc(toc: list, keyword: str, max_depth: int) -> list[tuple]:
    """
    Search for TOC entries containing the keyword, including their sub-entries.
    Returns a list of tuples: (level, title, page, is_match).
    """
    keyword_lower = keyword.lower()
    matched       = []
    seen          = set()

    for i, (level, title, page) in enumerate(toc):
        if level > max_depth:
            continue
        if keyword_lower not in title.lower():
            continue

        key = (level, title, page)
        if key not in seen:
            seen.add(key)
            matched.append((level, title, page, True))

        # Include direct sub-entries under the matched chapter
        for j in range(i + 1, min(i + 20, len(toc))):
            sub_level, sub_title, sub_page = toc[j]
            if sub_level <= level:
                break  # Reached the end of the current chapter's scope
            if sub_level > max_depth:
                continue
            
            sub_key = (sub_level, sub_title, sub_page)
            if sub_key not in seen:
                seen.add(sub_key)
                matched.append((sub_level, sub_title, sub_page, False))

    return matched


# ─── Input Schema ─────────────────────────────────────────────────────────────
class TOCSearchInput(BaseModel):
    """Input schema for tableContentSearchTool."""

    topic_keyword: str = Field(
        ...,
        description=(
            "The target topic keyword to search for in the textbook's Table of Contents. "
            "Example: 'sorting', 'graph', 'dynamic programming', 'quicksort'. "
            "MUST be a single keyword or a short phrase. DO NOT use long sentences."
        ),
    )
    max_depth: int = Field(
        default=3,
        description="Depth of the TOC hierarchy to retrieve (1=Chapters only, 2=Sub-chapters, 3=Sub-sub-chapters).",
    )


# ─── Tool Class ───────────────────────────────────────────────────────────────
class TableContentSearchTool(BaseTool):
    """
    Searches the Table of Contents (TOC) of reference books for a specific topic.
    
    This should be used EARLY in the material decomposition/planning phase to establish 
    a valid pedagogical hierarchy (Chapter → Sub-Chapter) and obtain page coordinates.
    """

    name: str = "Search Textbook Table of Contents"
    description: str = (
        "Search the Table of Contents (TOC) of a reference textbook for a given topic keyword. "
        "Use this tool FIRST during the material planning phase to map out the correct pedagogical order "
        "of chapters and to obtain accurate page numbers. "
        "Input: A short topic keyword (e.g., 'sorting algorithms'). "
        "Output: A structured list of relevant chapters, sub-chapters, and their exact page numbers. "
        "WARNING: This tool DOES NOT extract the actual reading content. It ONLY returns the TOC structure. "
        "To read the actual content, pass the page numbers found here to the RAGSearchTool."
    )
    args_schema: Type[BaseModel] = TOCSearchInput

    def _run(self, topic_keyword: str, max_depth: int = 3) -> str:
        if not _REFERENCES_DIR.exists():
            return (
                f"[ERROR] The references/ directory was not found at {_REFERENCES_DIR}. "
                "Please ensure the reference textbooks are placed in the references/ folder."
            )

        pdf_files = list(_REFERENCES_DIR.glob("*.pdf"))
        if not pdf_files:
            return "[ERROR] No PDF files found in the references/ folder."

        all_results = []

        for pdf_path in pdf_files:
            try:
                doc = fitz.open(str(pdf_path))
                toc = doc.get_toc()
                doc.close()
            except Exception as e:
                all_results.append(f"[{pdf_path.name}] ❌ Failed to read TOC: {e}")
                continue

            if not toc:
                all_results.append(
                    f"[{pdf_path.name}] ⚠️ This PDF does not have digital TOC bookmarks."
                )
                continue

            matched = _search_toc(toc, topic_keyword, max_depth)

            if not matched:
                # Compact fallback: one-liner with available section names only.
                # Filter out boilerplate entries so the hint is actually useful.
                _skip = {"copyright", "preface", "index", "bibliography", "contents",
                         "appendix", "about", "acknowledgment", "acknowledgement"}
                sections = [
                    t for l, t, p in toc
                    if l == 1 and t.lower() not in _skip and not t.lower().startswith("appendix")
                ]
                hint = " | ".join(f'"{s}"' for s in sections[:6])
                all_results.append(
                    f"[{pdf_path.name}] No match for '{topic_keyword}'. "
                    f"Available sections: {hint}"
                )
                continue

            lines = [f"📚 [{pdf_path.name}] — Relevant TOC sections for '{topic_keyword}':\n"]
            lines.extend(_format_toc_entry(l, t, p, m) for l, t, p, m in matched)
            all_results.append("\n".join(lines))

        return "\n\n".join(all_results) if all_results else (
            f"No relevant TOC sections found for the keyword '{topic_keyword}'."
        )