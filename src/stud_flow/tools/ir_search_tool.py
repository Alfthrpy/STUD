"""
ir_search_tool.py — Information Retrieval Search Tool
======================================================
CrewAI tool wrapper untuk semantic vector search ke IR index (ChromaDB).
Digunakan oleh agent untuk mendapatkan kutipan materi akurat dari buku referensi.

Cara Kerja:
  1. Query di-embed menggunakan embedder sesuai IR_EMBEDDER env var
  2. ChromaDB melakukan cosine similarity search terhadap IR index
  3. Chunk relevan dikembalikan beserta metadata lengkap (chapter, section, content_type)

Konfigurasi (via .env):
  IR_EMBEDDER=local        → Jina lokal (default, pakai GPU jika tersedia)
  IR_EMBEDDER=openrouter   → Nemotron via OpenRouter API
  IR_TOOL_COOLDOWN_SECONDS → Jeda antar tool call dalam detik (default: 2.0)

Logging:
  Setiap pemanggilan tool di-log ke output/ir_search_log.jsonl (1 JSON per baris).
  Set env var IR_CREW_NAME dan IR_TASK_NAME sebelum kickoff jika ingin konteks crew/task.
"""

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from stud_flow.ir.store import get_collection


# ─── Logging ──────────────────────────────────────────────────────────────────
_LOG_PATH = Path("output/log") / "ir_search_log.jsonl"
_IR_CALL_LOCK = threading.Lock()
_last_ir_call_finished = 0.0


def _cooldown_seconds() -> float:
    """Return the configured delay between completed IR calls."""
    try:
        return max(0.0, float(os.environ.get("IR_TOOL_COOLDOWN_SECONDS", "2.0")))
    except ValueError:
        return 2.0


def _wait_for_ir_cooldown() -> None:
    """Wait until the process-wide IR tool cooldown has elapsed."""
    remaining = _cooldown_seconds() - (time.monotonic() - _last_ir_call_finished)
    if remaining > 0:
        print(f"  IR tool cooldown: waiting {remaining:.1f}s before next query...")
        time.sleep(remaining)

def _log_ir_call(
    query: str,
    top_k: int,
    content_type: str | None,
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
        "content_type": content_type,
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
    """Input schema for IRSearchTool."""

    query: str = Field(
        ...,
        description=(
            "English textbook query to search in the reference index. "
            "Use English technical terms even when the final course output is not English. "
            "Good: 'How does quicksort partition an array around a pivot element?' "
            "Bad: 'Bagaimana cara kerja quicksort?' or 'quicksort'"
        ),
    )
    top_k: int = Field(
        default=4,
        description="Jumlah chunk paling relevan yang dikembalikan (default: 4, maks: 8).",
    )
    min_score: float = Field(
        default=0.35,
        description="Threshold minimum similarity score (0.0–1.0). Chunk di bawah ini diabaikan.",
    )
    content_type: str | None = Field(
        default=None,
        description=(
            "Filter opsional berdasarkan tipe konten chunk. "
            "Pilihan yang tersedia: 'algorithm', 'exercise', 'exposition'. "
            "Kosongkan untuk tidak memfilter (direkomendasikan untuk sebagian besar query)."
        ),
    )


# ─── Tool Class ───────────────────────────────────────────────────────────────
class IRSearchTool(BaseTool):
    """
    Find specific material explanations from reference books using Information Retrieval.
    
    Use this tool to:
    - Obtain detailed explanations of an algorithm/concept from textbooks
    - Verify the accuracy of factual claims (definitions, complexity, pseudocode)
    - Get direct quotations that can be cited as slide references
    
    GOOD QUERY TIPS:
    - Use complete question sentences, not single words
    - Include context: "In the context of sorting algorithms, what is..."
    - For pseudocode: "Show the pseudocode or steps of [algorithm name]"
    - Use content_type="algorithm" for pseudocode/steps; "exposition" for explanations
    - Omit content_type for most queries (available types: algorithm, exercise, exposition)
    - Use content_type="algorithm" if pseudocode/steps are required
    """

    name: str = "Search Textbook Reference (IR)"
    description: str = (
        "Find specific material explanations from reference books using Information Retrieval.\n"
        "Calls are queued automatically; wait for each result before making another call.\n"
        "\n"
        "Use this tool to:\n"
        "- Obtain detailed explanations of algorithms/concepts from textbooks\n"
        "- Verify factual claims (definitions, complexity, pseudocode)\n"
        "- Get direct quotations for slide references\n"
        "\n"
        "GOOD QUERY TIPS:\n"
        "- Use complete question sentences, not single words\n"
        "- Include context: 'In the context of sorting algorithms, what is...'\n"
        "- For pseudocode: 'Show the pseudocode or steps of [algorithm name]'\n"
        "- Use content_type='algorithm' for pseudocode/steps\n"
        "- Use content_type='exposition' for explanatory passages\n"
        "- Omit content_type for most queries — available: algorithm, exercise, exposition\n"
        "\n"
        "Input: specific question query + optional content_type filter.\n"
        "Output: relevant text quotations with page, chapter, section, and content type."
    )
    args_schema: Type[BaseModel] = IRSearchInput

    def _run(
        self,
        query: str,
        top_k: int = 4,
        min_score: float = 0.35,
        content_type: str | None = None,
    ) -> str:
        global _last_ir_call_finished

        # Queue concurrent calls so the local embedding model is never loaded or
        # queried by multiple agent tool calls at the same time.
        with _IR_CALL_LOCK:
            _wait_for_ir_cooldown()
            try:
                return self._run_serialized(query, top_k, min_score, content_type)
            finally:
                _last_ir_call_finished = time.monotonic()

    def _run_serialized(
        self,
        query: str,
        top_k: int,
        min_score: float,
        content_type: str | None,
    ) -> str:
        top_k = min(max(1, top_k), 8)  # Clamp 1–8

        try:
            collection = get_collection()
        except Exception as e:
            return f"[ERROR] IR index unavailable: {e}"

        where = {"content_type": content_type} if content_type else None

        try:
            kwargs: dict = dict(
                query_texts=[query],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )
            if where:
                kwargs["where"] = where
            results = collection.query(**kwargs)
        except Exception as e:
            return f"[ERROR] Gagal query IR index: {e}"

        docs      = results["documents"][0]
        metas     = results["metadatas"][0]
        distances = results["distances"][0]

        # ChromaDB cosine: distance = 1 - similarity
        filtered = [
            (doc, meta, 1 - dist)
            for doc, meta, dist in zip(docs, metas, distances)
            if (1 - dist) >= min_score
        ]

        if not filtered:
            best = max(1 - d for d in distances) if distances else 0
            _log_ir_call(query, top_k, content_type, 0, [])
            return (
                f"No relevant content found for query: '{query}'\n"
                f"(Threshold: {min_score:.0%}, highest score: {best:.1%})\n"
                "Try: (1) lower min_score, (2) rephrase query, "
                "atau (3) hapus filter content_type."
            )

        lines = [
            f"🔍 IR Results for: \"{query}\"",
            f"   {len(filtered)}/{top_k} chunks found (threshold ≥{min_score:.0%}):\n",
        ]

        for i, (doc, meta, score) in enumerate(filtered, 1):
            source  = meta.get("source", "Unknown")
            page    = meta.get("page", "?")
            chapter = meta.get("chapter", "")
            section = meta.get("section", "")
            ctype   = meta.get("content_type", "")

            location = f"📄 {Path(source).stem} — Hal. {page}"
            if chapter:
                location += f" | {chapter}"
            if section:
                location += f" | {section}"
            if ctype:
                location += f" | {ctype}"

            lines += [
                f"[{i}] Skor: {score:.1%} | {location}",
                "─" * 60,
                doc.strip(),
                "",
            ]

        last_meta = filtered[-1][1]
        lines.append(
            f"Format sitasi: ({Path(last_meta.get('source','?')).stem}, "
            f"hal. {last_meta.get('page','?')})"
        )

        _log_ir_call(query, top_k, content_type, len(filtered), [s for _, _, s in filtered])
        return "\n".join(lines)
