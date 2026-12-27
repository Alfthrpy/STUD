"""
ir_search_tool.py — Tool pencarian sumber untuk agent
=====================================================
Dua mode, dipilih lewat STUD_RETRIEVER:
  hybrid (default) → BM25 atas PDF di references/ + Wikipedia + OpenAlex (tanpa embedding)
  vector           → ChromaDB versi skripsi; butuh `uv sync --extra vector` dan scripts/embed.py

Setiap panggilan dicatat ke output/ir_search_log.jsonl.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from stud_flow import sources


# ─── Logging ──────────────────────────────────────────────────────────────────
_LOG_PATH = Path("output") / "ir_search_log.jsonl"

def _log_ir_call(
    query: str,
    top_k: int,
    n_results: int,
    scores: list[float],
) -> None:
    """Append one JSON line to the IR execution log."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "crew":         os.environ.get("IR_CREW_NAME",  "unknown_crew"),
        "task":         os.environ.get("IR_TASK_NAME",  "unknown_task"),
        "query":        query,
        "top_k":        top_k,
        "n_results":    n_results,
        "scores":       [round(s, 4) for s in scores],
    }
    try:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass  # Logging failure should never crash the pipeline


# ─── Input Schema ─────────────────────────────────────────────────────────────
class IRSearchInput(BaseModel):
    """Input schema untuk IRSearchTool."""

    query: str = Field(
        ...,
        description="Specific question or concept, preferably in English. Example: 'worst-case running time of quicksort'",
    )
    top_k: int = Field(default=4, description="Number of excerpts to return (1-8).")


# ─── Tool Class ───────────────────────────────────────────────────────────────
class IRSearchTool(BaseTool):
    """Cari kutipan dari buku referensi dan sumber terbuka."""

    name: str = "Search Course References"
    description: str = (
        "Find excerpts from the course's reference textbooks and open sources to verify factual claims "
        "(definitions, complexity, behaviour). Use one specific English query per call. "
        "Returns excerpts with title and page. If nothing is found, rely on your own knowledge."
    )
    args_schema: Type[BaseModel] = IRSearchInput

    def _run(self, query: str, top_k: int = 4) -> str:
        top_k = min(max(1, top_k), 8)
        if os.environ.get("STUD_RETRIEVER", "hybrid") == "vector":
            return self._vector(query, top_k)
        passages = sources.library().search(query, top_k)
        if not passages and sources.web_enabled():
            passages = sources.search_wikipedia([query])
        _log_ir_call(query, top_k, len(passages), [])
        if not passages:
            return f"No relevant excerpt found for: {query!r}. Rely on your own knowledge."
        return sources.format_passages(passages)

    @staticmethod
    def _vector(query: str, top_k: int, min_score: float = 0.35) -> str:
        from stud_flow.ir.store import get_collection

        try:
            res = get_collection().query(
                query_texts=[query], n_results=top_k, include=["documents", "metadatas", "distances"]
            )
        except Exception as e:  # noqa: BLE001
            return f"[ERROR] {e}"
        # ChromaDB cosine: distance = 1 - similarity
        hits = [
            (doc, meta, 1 - dist)
            for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
            if 1 - dist >= min_score
        ]
        _log_ir_call(query, top_k, len(hits), [s for _, _, s in hits])
        if not hits:
            return f"No relevant excerpt found for: {query!r}. Rely on your own knowledge."
        return sources.format_passages([
            sources.Passage(Path(m.get("source", "?")).stem, doc.strip(), f"hal. {m.get('page', '?')}, {m.get('section', '')}")
            for doc, m, _ in hits
        ])
