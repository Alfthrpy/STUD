"""
query.py — Information Retrieval (IR) Debug & Testing Script
=============================================================
Gunakan setelah embed.py berhasil membangun IR index.
Menguji akurasi retrieval dari ChromaDB tanpa menjalankan agent.

Mode interaktif:
    uv run --extra vector scripts/query.py

Mode single query:
    uv run --extra vector scripts/query.py --q "jelaskan konsep inheritance dalam OOP"

Mode verbose (tampilkan full teks chunk):
    uv run --extra vector scripts/query.py --verbose

Pilih embedder (harus sama dengan yang dipakai saat embed!):
    uv run --extra vector scripts/query.py --q "..." --embedder local
    uv run --extra vector scripts/query.py --q "..." --embedder openrouter
"""

import argparse
import os
import sys
import time
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from stud_flow.ir.embedders import get_embedding_function, OPENROUTER_EMBED_MODEL, LOCAL_JINA_MODEL

# ─── Load environment ──────────────────────────────────────────────────────────
load_dotenv()
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")

# ─── Konfigurasi ──────────────────────────────────────────────────────────────
STORE_PATH      = Path(__file__).parents[1] / "knowledge_store"
COLLECTION_NAME = "stud_references"
TOP_K           = 5      # Ambil 5 chunk paling relevan
SCORE_THRESHOLD = 0.25   # Buang hasil dengan similarity < 25%
PREVIEW_LEN     = 400    # Karakter yang ditampilkan per chunk (mode ringkas)


# ─── Query Engine ─────────────────────────────────────────────────────────────
def get_collection(embedder_type: str = "local"):
    """Load ChromaDB collection yang sudah ada."""
    if not STORE_PATH.exists():
        print("❌ knowledge_store/ tidak ditemukan.")
        print("   Jalankan embed.py terlebih dahulu.")
        sys.exit(1)

    if embedder_type == "openrouter" and not OPENROUTER_API_KEY:
        print("❌ ERROR: OPENROUTER_API_KEY tidak ditemukan di .env")
        sys.exit(1)

    ef     = get_embedding_function(embedder_type, api_key=OPENROUTER_API_KEY)
    client = chromadb.PersistentClient(path=str(STORE_PATH))

    collections = [c.name for c in client.list_collections()]
    if COLLECTION_NAME not in collections:
        print(f"❌ Collection '{COLLECTION_NAME}' tidak ditemukan.")
        print(f"   Jalankan embed.py terlebih dahulu.")
        sys.exit(1)

    return client.get_collection(name=COLLECTION_NAME, embedding_function=ef)


def query_rag(collection, query_text: str, verbose: bool = False):
    """
    Eksekusi RAG query dan tampilkan hasil dengan metadata lengkap.
    Metrik yang ditampilkan: Cosine Similarity Score, Heading, Page, Sumber file.
    """
    print(f"\n🔍 Query: \"{query_text}\"")
    print(f"   Mencari Top-{TOP_K} chunks paling relevan...\n")

    start_t = time.perf_counter()
    results = collection.query(
        query_texts=[query_text],
        n_results=TOP_K,
        include=["documents", "metadatas", "distances"],
    )
    elapsed = time.perf_counter() - start_t

    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]  # ChromaDB cosine: distance = 1 - similarity

    # Filter hasil di bawah threshold
    filtered = [
        (doc, meta, 1 - dist)
        for doc, meta, dist in zip(documents, metadatas, distances)
        if (1 - dist) >= SCORE_THRESHOLD
    ]

    print(f"⚡ Latency retrieval: {elapsed*1000:.1f}ms")
    print(f"📊 Hasil: {len(filtered)}/{TOP_K} chunks melewati threshold (≥{SCORE_THRESHOLD:.0%})")
    print(f"{'─'*60}")

    if not filtered:
        print("⚠️  Tidak ada chunk yang cukup relevan ditemukan.")
        print(f"   Coba turunkan SCORE_THRESHOLD (saat ini {SCORE_THRESHOLD})")
        print(f"   atau gunakan query yang lebih spesifik.\n")
        return

    for rank, (doc, meta, score) in enumerate(filtered, start=1):
        source   = meta.get("source", "unknown")
        page     = meta.get("page", "?")
        chapter  = meta.get("chapter", "")
        section  = meta.get("section", "")
        ctype    = meta.get("content_type", "")
        bar      = "█" * int(score * 20) + "░" * (20 - int(score * 20))

        print(f"\n  [{rank}] Score: {score:.4f} |{bar}|")
        print(f"       📁 Sumber  : {source} (hal. {page})")
        if chapter:
            print(f"       📖 Chapter : {chapter}")
        if section:
            print(f"       📑 Section : {section}")
        if ctype:
            print(f"       🏷️  Type    : {ctype}")
        print(f"       📝 Preview :")

        if verbose:
            print(f"\n{doc}\n")
        else:
            preview = doc[:PREVIEW_LEN].replace("\n", " ")
            if len(doc) > PREVIEW_LEN:
                preview += "..."
            print(f"  {preview}")

    print(f"\n{'─'*60}")


def show_stats(collection, embedder_type: str):
    """Tampilkan statistik collection yang tersimpan."""
    count = collection.count()
    if count > 0:
        sample  = collection.get(limit=1000, include=["metadatas"])
        sources = list(set(m["source"] for m in sample["metadatas"]))
    else:
        sources = []

    embed_model = LOCAL_JINA_MODEL if embedder_type == "local" else OPENROUTER_EMBED_MODEL

    print(f"\n{'='*60}")
    print(f"  📚 STUD Knowledge Store — Statistik")
    print(f"{'='*60}")
    print(f"  Total chunks tersimpan : {count}")
    print(f"  Sumber buku            : {len(sources)}")
    for src in sources:
        src_count = sum(1 for m in sample["metadatas"] if m["source"] == src)
        print(f"    • {src} ({src_count} chunks)")
    print(f"  Storage path           : {STORE_PATH}")
    print(f"  Embedder               : {embedder_type} ({embed_model})")
    print(f"  Top-K per query        : {TOP_K}")
    print(f"  Score threshold        : {SCORE_THRESHOLD:.0%}")
    print(f"{'='*60}\n")


# ─── Entry Point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Query tester untuk RAG Knowledge Store STUD Flow"
    )
    parser.add_argument("--q",        type=str, default=None,        help="Query langsung (non-interaktif)")
    parser.add_argument("--verbose",  action="store_true",           help="Tampilkan full teks setiap chunk")
    parser.add_argument("--stats",    action="store_true",           help="Hanya tampilkan statistik collection")
    parser.add_argument("--embedder", type=str, choices=["local", "openrouter"], default="local",
                        help="Embedding function (harus sama dengan yang dipakai saat embed)")
    args = parser.parse_args()

    collection = get_collection(embedder_type=args.embedder)

    if args.stats:
        show_stats(collection, args.embedder)
        sys.exit(0)

    # Mode single query
    if args.q:
        show_stats(collection, args.embedder)
        query_rag(collection, args.q, verbose=args.verbose)
        sys.exit(0)

    # Mode interaktif
    show_stats(collection, args.embedder)
    print("💬 Mode Interaktif — ketik 'exit' atau 'q' untuk keluar")
    print("   Tambahkan '--verbose' di akhir query untuk teks penuh\n")

    while True:
        try:
            raw = input("Query > ").strip()
            if not raw or raw.lower() in ("exit", "q", "quit"):
                print("👋 Keluar dari tester.")
                break

            verbose = raw.endswith("--verbose")
            query   = raw.removesuffix("--verbose").strip()
            query_rag(collection, query, verbose=verbose)

        except KeyboardInterrupt:
            print("\n👋 Keluar.")
            break
