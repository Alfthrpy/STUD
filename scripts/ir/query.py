"""
Script buat ngetes hasil retrieval dari knowledge store.
Dipakai waktu debugging: cek query masuk, chunk apa yang kebawa, skornya berapa.
"""

import argparse
import os
import sys
import time
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from stud_flow.ir.embedders import get_embedding_function, OPENROUTER_EMBED_MODEL, LOCAL_JINA_MODEL

load_dotenv()
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")

STORE_PATH = Path(__file__).parents[2] / "knowledge_store"
COLLECTION_NAME = "stud_references"
TOP_K = 5
SCORE_THRESHOLD = 0.25   # buang hasil di bawah 25% similarity
PREVIEW_LEN = 400        # panjang preview per chunk kalau bukan mode verbose


def get_collection(embedder_type: str = "local"):
    if not STORE_PATH.exists():
        print("knowledge_store/ belum ada, jalankan embed.py dulu.")
        sys.exit(1)

    if embedder_type == "openrouter" and not OPENROUTER_API_KEY:
        print("OPENROUTER_API_KEY belum diset di .env")
        sys.exit(1)

    ef = get_embedding_function(embedder_type, api_key=OPENROUTER_API_KEY)
    client = chromadb.PersistentClient(path=str(STORE_PATH))

    if COLLECTION_NAME not in [c.name for c in client.list_collections()]:
        print(f"Collection '{COLLECTION_NAME}' nggak ketemu, jalankan embed.py dulu.")
        sys.exit(1)

    return client.get_collection(name=COLLECTION_NAME, embedding_function=ef)


def query_rag(collection, query_text: str, verbose: bool = False):
    print(f"\nQuery: \"{query_text}\"")

    start_t = time.perf_counter()
    results = collection.query(
        query_texts=[query_text],
        n_results=TOP_K,
        include=["documents", "metadatas", "distances"],
    )
    elapsed = time.perf_counter() - start_t

    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]  # chroma pakai cosine distance = 1 - similarity

    filtered = [
        (doc, meta, 1 - dist)
        for doc, meta, dist in zip(documents, metadatas, distances)
        if (1 - dist) >= SCORE_THRESHOLD
    ]

    print(f"Retrieval {elapsed*1000:.1f}ms, {len(filtered)}/{TOP_K} chunk lolos threshold ({SCORE_THRESHOLD:.0%})")
    print("-" * 60)

    if not filtered:
        print("Nggak ada chunk yang cukup relevan.")
        print(f"Coba turunkan SCORE_THRESHOLD (sekarang {SCORE_THRESHOLD}) atau pakai query yang lebih spesifik.\n")
        return

    for rank, (doc, meta, score) in enumerate(filtered, start=1):
        source = meta.get("source", "unknown")
        page = meta.get("page", "?")
        chapter = meta.get("chapter", "")
        section = meta.get("section", "")
        ctype = meta.get("content_type", "")

        print(f"\n[{rank}] score {score:.4f} | {source} (hal. {page})")
        if chapter:
            print(f"    chapter: {chapter}")
        if section:
            print(f"    section: {section}")
        if ctype:
            print(f"    type: {ctype}")

        if verbose:
            print(f"\n{doc}\n")
        else:
            preview = doc[:PREVIEW_LEN].replace("\n", " ")
            if len(doc) > PREVIEW_LEN:
                preview += "..."
            print(f"    {preview}")

    print("\n" + "-" * 60)


def show_stats(collection, embedder_type: str):
    count = collection.count()
    if count > 0:
        sample = collection.get(limit=1000, include=["metadatas"])
        sources = list(set(m["source"] for m in sample["metadatas"]))
    else:
        sample = {"metadatas": []}
        sources = []

    embed_model = LOCAL_JINA_MODEL if embedder_type == "local" else OPENROUTER_EMBED_MODEL

    print("\n" + "=" * 60)
    print("Knowledge store — statistik")
    print("=" * 60)
    print(f"Total chunk : {count}")
    print(f"Jumlah buku : {len(sources)}")
    for src in sources:
        src_count = sum(1 for m in sample["metadatas"] if m["source"] == src)
        print(f"  - {src} ({src_count} chunk)")
    print(f"Path        : {STORE_PATH}")
    print(f"Embedder    : {embedder_type} ({embed_model})")
    print(f"Top-K       : {TOP_K}")
    print(f"Threshold   : {SCORE_THRESHOLD:.0%}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Query tester untuk knowledge store")
    parser.add_argument("--q", type=str, default=None, help="query langsung, non-interaktif")
    parser.add_argument("--verbose", action="store_true", help="tampilkan teks penuh tiap chunk")
    parser.add_argument("--stats", action="store_true", help="cuma tampilkan statistik")
    parser.add_argument("--embedder", type=str, choices=["local", "openrouter"], default="local",
                        help="harus sama dengan yang dipakai waktu embed")
    args = parser.parse_args()

    collection = get_collection(embedder_type=args.embedder)

    if args.stats:
        show_stats(collection, args.embedder)
        sys.exit(0)

    if args.q:
        show_stats(collection, args.embedder)
        query_rag(collection, args.q, verbose=args.verbose)
        sys.exit(0)

    # mode interaktif
    show_stats(collection, args.embedder)
    print("Mode interaktif — ketik 'exit' atau 'q' buat keluar.")
    print("Tambahin '--verbose' di akhir query kalau mau teks penuh.\n")

    while True:
        try:
            raw = input("Query > ").strip()
            if not raw or raw.lower() in ("exit", "q", "quit"):
                break

            verbose = raw.endswith("--verbose")
            query = raw.removesuffix("--verbose").strip()
            query_rag(collection, query, verbose=verbose)

        except KeyboardInterrupt:
            print()
            break
