"""
stud_flow.ir.store — ChromaDB Singleton untuk Information Retrieval
====================================================================
Satu-satunya tempat koneksi ke ChromaDB dibuka di seluruh project.
Semua komponen yang butuh akses ke IR index harus import dari sini.

Desain:
  - Lazy-loaded: koneksi dibuka hanya saat pertama kali diakses
  - Singleton per process: tidak re-connect di setiap tool call
  - Embedder dikonfigurasi via environment variable

Variabel lingkungan:
  IR_EMBEDDER        : "local" atau "openrouter" (default: "local")
  OPENROUTER_API_KEY : wajib jika IR_EMBEDDER=openrouter
"""

import os
import threading
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from stud_flow.ir.embedders import get_embedding_function

load_dotenv()

# ─── Konfigurasi ──────────────────────────────────────────────────────────────
STORE_PATH      = Path(__file__).parents[3] / "knowledge_store"
COLLECTION_NAME = "stud_references"
IR_EMBEDDER     = os.environ.get("IR_EMBEDDER", "local")   # "local" | "openrouter"
OPENROUTER_KEY  = os.environ.get("OPENROUTER_API_KEY", "")

# ─── Singleton state ──────────────────────────────────────────────────────────
_collection = None
_collection_lock = threading.Lock()
_warmup_done = False
_warmup_lock = threading.Lock()


def get_collection():
    """
    Lazy-load dan kembalikan ChromaDB collection (singleton).
    Koneksi dibuat sekali, dipakai ulang di semua tool call dalam satu process.

    Raises:
        RuntimeError: jika knowledge_store belum dibuat (embed.py belum dijalankan)
        RuntimeError: jika IR_EMBEDDER=openrouter tapi API key tidak ada
    """
    global _collection
    if _collection is not None:
        return _collection

    # Multiple CrewAI tool calls can arrive together. Only one call may initialize
    # ChromaDB and load the embedding model; the others wait and reuse the singleton.
    with _collection_lock:
        if _collection is not None:
            return _collection

        if not STORE_PATH.exists():
            raise RuntimeError(
                f"knowledge_store/ tidak ditemukan di {STORE_PATH}.\n"
                "Jalankan 'uv run scripts/embed.py --pdf references/<buku>.pdf' terlebih dahulu."
            )

        if IR_EMBEDDER == "openrouter" and not OPENROUTER_KEY:
            raise RuntimeError(
                "IR_EMBEDDER=openrouter tapi OPENROUTER_API_KEY tidak ditemukan di .env"
            )

        ef     = get_embedding_function(IR_EMBEDDER, api_key=OPENROUTER_KEY)
        client = chromadb.PersistentClient(path=str(STORE_PATH))

        available = [c.name for c in client.list_collections()]
        if COLLECTION_NAME not in available:
            raise RuntimeError(
                f"Collection '{COLLECTION_NAME}' tidak ditemukan di knowledge_store.\n"
                "Jalankan scripts/embed.py terlebih dahulu."
            )

        _collection = client.get_collection(name=COLLECTION_NAME, embedding_function=ef)
        return _collection


def warm_up_ir(query: str = "data structures algorithms", n_results: int = 1) -> None:
    """
    Force-load the IR collection and embedding model before agent tool calls begin.

    This prevents the first evidence task from paying the model-loading cost while
    the agent is already trying to issue tool calls. Safe to call multiple times;
    only the first call in a process performs the warm-up query.
    """
    global _warmup_done
    if _warmup_done:
        return

    with _warmup_lock:
        if _warmup_done:
            return

        collection = get_collection()
        collection.query(
            query_texts=[query],
            n_results=max(1, n_results),
            include=["documents", "metadatas", "distances"],
        )
        _warmup_done = True
