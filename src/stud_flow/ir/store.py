"""
stud_flow.ir.store — ChromaDB Singleton untuk Information Retrieval

Variable:
  IR_EMBEDDER        
  OPENROUTER_API_KEY 
"""

import os
import threading
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from stud_flow.ir.embedders import get_embedding_function

load_dotenv()

STORE_PATH      = Path(__file__).parents[3] / "knowledge_store"
COLLECTION_NAME = "stud_references"
IR_EMBEDDER     = os.environ.get("IR_EMBEDDER", "local")   # "local" | "openrouter"
OPENROUTER_KEY  = os.environ.get("OPENROUTER_API_KEY", "")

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

    with _collection_lock:
        if _collection is not None:
            return _collection

        if not STORE_PATH.exists():
            raise RuntimeError(
                f"knowledge_store/ tidak ditemukan di {STORE_PATH}.\n"
                "Jalankan 'uv run scripts/ir/embed.py --pdf references/<buku>.pdf' terlebih dahulu."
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
