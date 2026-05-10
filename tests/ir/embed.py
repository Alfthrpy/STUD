"""
embed.py — Information Retrieval (IR) Indexing Pipeline
========================================================
Membangun IR index dari buku referensi PDF ke ChromaDB.
Stack: PyMuPDF (parse) → Chonkie SemanticChunker (chunk) → Embedder (index) → ChromaDB (store)

Improvements v3:
  1. Cross-page chunking  — chunk per dokumen penuh, bukan per halaman
  2. Contextual headers   — prepend chapter/section sebelum embed (vektor lebih akurat)
  3. Rich metadata        — chapter/section dari TOC + content_type via regex

Jalankan SATU KALI per buku referensi:
    uv run tests/ir/embed.py --pdf references/IntroductiontoAlgorithms.pdf

Setelah selesai, IR index tersimpan permanen di ./knowledge_store/
"""

import argparse
import bisect
import hashlib
import os
import re
import sys
import time
from pathlib import Path

import chromadb
import fitz  # PyMuPDF
from chromadb import EmbeddingFunction, Documents, Embeddings
from chonkie import SemanticChunker, OverlapRefinery
from dotenv import load_dotenv

from stud_flow.ir.embedders import get_embedding_function, OPENROUTER_EMBED_MODEL, LOCAL_JINA_MODEL

# ─── Load environment ──────────────────────────────────────────────────────────
load_dotenv()
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
if not OPENROUTER_API_KEY:
    print("ERROR: OPENROUTER_API_KEY tidak ditemukan di .env")
    sys.exit(1)

# ─── Konfigurasi ──────────────────────────────────────────────────────────────
STORE_PATH      = Path(__file__).parents[2] / "knowledge_store"
COLLECTION_NAME = "stud_references"
BATCH_SIZE      = 16

# ─── SemanticChunker config ──────────────────────────────────────────────────
SEMANTIC_EMBEDDING_MODEL = "minishlab/potion-base-8M"
SEMANTIC_CHUNK_SIZE      = 512
SEMANTIC_THRESHOLD       = 0.5
OVERLAP_CONTEXT_SIZE     = 64

# ─── Content-type patterns (regex, tanpa LLM) ────────────────────────────────
# Urutan penting: lebih spesifik dulu
CONTENT_TYPE_PATTERNS = [
    ("exercise",   r"^(Exercise|Problem|Latihan|Soal|Practice)\s*[\d\.\-]*\s*[:\.]?"),
    ("example",    r"^(Example|Contoh|Ilustrasi|Figure|Gambar)\s*[\d\.\-]*\s*[:\.]?"),
    ("proof",      r"^(Proof|Pembuktian|Bukti)\s*[:\.]?"),
    ("theorem",    r"^(Theorem|Lemma|Corollary|Proposition|Teorema)\s*[\d\.\-]*\s*[:\.]?"),
    ("definition", r"^(Definition|Definisi)\s*[\d\.\-]*\s*[:\.]?"),
    ("algorithm",  r"^(Algorithm|Algoritma|Procedure|ALGORITHM)\s*[\d\.\-]*\s*[:\.]?"),
]

def detect_content_type(text: str) -> str:
    """
    Deteksi tipe konten chunk via regex.
    Tidak butuh LLM call — instant, zero cost.
    Fallback ke 'exposition' (teks penjelasan umum).
    """
    first_line = text.strip().split("\n")[0]
    for ctype, pattern in CONTENT_TYPE_PATTERNS:
        if re.match(pattern, first_line, re.IGNORECASE):
            return ctype
    return "exposition"



# ─── [IMPROVEMENT 3] TOC → page-to-section map ───────────────────────────────
def build_page_section_map(doc: fitz.Document) -> dict:
    """
    Ekstrak Table of Contents dari PDF dan buat mapping:
        page_number → {"chapter": str, "section": str}

    Menggunakan fitz.get_toc() yang sudah ada di PyMuPDF — zero dependency baru.
    Kalau PDF tidak punya TOC (misal scan), semua halaman dapat string kosong.
    """
    toc = doc.get_toc()  # [[level, title, page_1indexed], ...]
    if not toc:
        return {}

    # Sort by page untuk jaga urutan (beberapa PDF TOC-nya tidak terurut)
    toc_sorted = sorted(toc, key=lambda x: x[2])

    # Pass pertama: tentukan chapter/section di setiap entry TOC
    # Level 1 = chapter, level 2 = section, level 3+ = subsection (diabaikan)
    anchors = []  # (page, chapter, section)
    current_chapter = ""
    current_section = ""

    for level, title, page in toc_sorted:
        if level == 1:
            current_chapter = title
            current_section = ""
        elif level == 2:
            current_section = title
        # level 3+ diabaikan — tidak perlu terlalu granular
        anchors.append((page, current_chapter, current_section))

    if not anchors:
        return {}

    # Pass kedua: isi semua halaman antar entry (carry-forward)
    page_map = {}
    for i, (page, chapter, section) in enumerate(anchors):
        next_page = anchors[i + 1][0] if i + 1 < len(anchors) else len(doc) + 1
        for p in range(page, next_page):
            page_map[p] = {"chapter": chapter, "section": section}

    return page_map


# ─── Step 1: PDF → Teks per Halaman (PyMuPDF) ────────────────────────────────
def extract_text_with_pymupdf(
    pdf_path: Path,
    start_page: int = 1,
    end_page: int = None,
) -> tuple[list[dict], dict]:
    """
    Ekstrak teks dan bangun page-to-section map dari TOC.

    Returns:
        pages     : list of {"text", "page"}
        page_map  : dict page_num → {"chapter", "section"}
    """
    print(f"Parsing PDF: {pdf_path.name} (Halaman {start_page} s.d {end_page or 'Akhir'}) ...")
    doc = fitz.open(str(pdf_path))

    # [IMPROVEMENT 3] Ambil TOC sekali di awal
    page_map = build_page_section_map(doc)
    if page_map:
        print(f"  TOC ditemukan: {len(set(v['chapter'] for v in page_map.values() if v['chapter']))} chapter(s)")
    else:
        print("  TOC tidak ditemukan — metadata chapter/section akan kosong")

    start_idx = max(0, start_page - 1)
    end_idx   = min(len(doc), end_page) if end_page else len(doc)

    pages = []
    for page_num in range(start_idx, end_idx):
        page      = doc[page_num]
        full_text = page.get_text("text").strip()
        if len(full_text) > 100:
            pages.append({"text": full_text, "page": page_num + 1})

    total_pages = len(doc)
    doc.close()
    print(f"  Selesai: {len(pages)} halaman diekstrak dari {total_pages} halaman total")
    return pages, page_map


# ─── [IMPROVEMENT 1] Cross-page chunking ─────────────────────────────────────
def chunk_with_semantic(pages: list[dict], page_map: dict) -> list[dict]:
    """
    [v2 vs v3]
    v2: looping chunk PER HALAMAN → konsep yang span 2 halaman terpotong paksa
    v3: gabung semua teks DULU → baru chunk sekali → SemanticChunker bisa lihat
        batas semantik sesungguhnya, bukan batas halaman fisik

    Setelah chunking, cari kembali nomor halaman tiap chunk via bisect
    pada page_boundaries yang sudah di-track saat membangun full_text.
    """
    print(f"\nMembangun full document untuk cross-page chunking...")

    # Gabung semua halaman, sisipkan separator, track posisi awal tiap halaman
    full_text        = ""
    page_boundaries  = []  # list of (start_char_pos, page_num)

    for page_data in pages:
        page_boundaries.append((len(full_text), page_data["page"]))
        full_text += page_data["text"] + "\n\n"

    boundary_starts = [b[0] for b in page_boundaries]
    boundary_pages  = [b[1] for b in page_boundaries]

    print(f"  Total karakter: {len(full_text):,}")
    print(f"  Chunking dengan SemanticChunker (model: {SEMANTIC_EMBEDDING_MODEL})...")

    chunker  = SemanticChunker(
        embedding_model=SEMANTIC_EMBEDDING_MODEL,
        chunk_size=SEMANTIC_CHUNK_SIZE,
        threshold=SEMANTIC_THRESHOLD,
    )
    refinery = OverlapRefinery(context_size=OVERLAP_CONTEXT_SIZE)

    raw_chunks     = chunker.chunk(full_text)
    refined_chunks = refinery.refine(raw_chunks)

    all_chunks  = []
    search_from = 0  # cursor untuk cari posisi chunk di full_text (hindari O(n²))

    for ch in refined_chunks:
        text = ch.text.strip()
        if len(text) < 80:
            continue

        # Cari posisi chunk di full_text menggunakan 40 karakter pertama sebagai anchor
        anchor   = text[:40].replace("\n", " ")
        char_pos = full_text.find(text[:40], search_from)
        if char_pos == -1:
            # Fallback: cari tanpa batasan cursor
            char_pos = full_text.find(text[:40])
        if char_pos != -1:
            search_from = char_pos + 1

        # Bisect untuk tentukan nomor halaman berdasarkan posisi karakter
        idx      = bisect.bisect_right(boundary_starts, char_pos) - 1
        page_num = boundary_pages[max(0, idx)]

        # Ambil info chapter/section dari page_map
        section_info = page_map.get(page_num, {"chapter": "", "section": ""})

        all_chunks.append({
            "text":    text,
            "page":    page_num,
            "chapter": section_info["chapter"],
            "section": section_info["section"],
            "tokens":  ch.token_count,
        })

    print(f"  Selesai: {len(all_chunks)} chunks semantik dibuat")
    return all_chunks


# ─── [IMPROVEMENT 2] Contextual header untuk embedding ───────────────────────
def build_embed_text(chunk: dict, source_name: str) -> str:
    """
    Prepend konteks chapter/section ke teks chunk SEBELUM di-embed.

    Kenapa ini penting:
        Tanpa konteks, "queue" dari chapter BFS dan "queue" dari chapter OS
        menghasilkan vektor yang sangat mirip padahal maknanya beda.
        Dengan header, model tahu chunk ini tentang "Graph Algorithms > BFS"
        sehingga vektor merefleksikan konteks yang lebih kaya.

    Teks yang DI-EMBED  : header + chunk (konteks penuh)
    Teks yang DI-SIMPAN : chunk saja (untuk ditampilkan ke agent)
    """
    parts = [f"Sumber: {source_name}"]
    if chunk.get("chapter"):
        parts.append(f"Chapter: {chunk['chapter']}")
    if chunk.get("section"):
        parts.append(f"Section: {chunk['section']}")
    header = " | ".join(parts)
    return f"{header}\n\n{chunk['text']}"


# ─── Step 3: Embed & Upsert ke ChromaDB ──────────────────────────────────────
def embed_and_store(chunks: list[dict], source_name: str, collection, ef, embedder_type: str):
    """
    Embed Setiap Chunk,
    lalu simpan ke ChromaDB dengan metadata lengkap.

    Yang di-EMBED  : build_embed_text(chunk) → teks dengan contextual header
    Yang di-SIMPAN : chunk["text"] → teks asli tanpa header
    """
    print(f"\nEmbedding {len(chunks)} chunks...")
    print(f"  Batch size: {BATCH_SIZE} chunks/request\n")

    total_batches = (len(chunks) + BATCH_SIZE - 1) // BATCH_SIZE
    embedded      = 0

    # Hitung distribusi content_type untuk info
    type_counts: dict[str, int] = {}

    for b_idx in range(0, len(chunks), BATCH_SIZE):
        batch     = chunks[b_idx : b_idx + BATCH_SIZE]
        batch_num = b_idx // BATCH_SIZE + 1

        ids = [
            hashlib.md5(f"{source_name}::{b_idx + i}".encode()).hexdigest()
            for i in range(len(batch))
        ]

        # [IMPROVEMENT 2] Teks untuk embed pakai contextual header
        texts_to_embed = [build_embed_text(c, source_name) for c in batch]

        # Teks yang disimpan tetap teks asli (tanpa header)
        texts_to_store = [c["text"] for c in batch]

        # [IMPROVEMENT 3] Metadata diperkaya dengan chapter, section, content_type
        metadatas = []
        for i, c in enumerate(batch):
            ctype = detect_content_type(c["text"])
            type_counts[ctype] = type_counts.get(ctype, 0) + 1
            metadatas.append({
                "source":       source_name,
                "page":         c["page"],
                "chapter":      c.get("chapter", ""),
                "section":      c.get("section", ""),
                "content_type": ctype,
                "tokens":       c["tokens"],
                "chunk_i":      b_idx + i,
            })

        embeddings = ef(texts_to_embed)

        collection.add(
            ids=ids,
            documents=texts_to_store,
            metadatas=metadatas,
            embeddings=embeddings,
        )

        embedded += len(batch)
        print(f"  Batch {batch_num}/{total_batches} — {embedded}/{len(chunks)} chunks disimpan")

        # Jeda antar batch untuk hindari rate limit jika pakai API OpenRouter
        if embedder_type == "openrouter" and b_idx + BATCH_SIZE < len(chunks):
            time.sleep(1.5)

    # Ringkasan distribusi content_type
    print(f"\n  Distribusi content_type:")
    for ctype, count in sorted(type_counts.items(), key=lambda x: -x[1]):
        bar = "█" * (count * 20 // len(chunks))
        print(f"    {ctype:<12} {count:>4}  {bar}")


# ─── Main Pipeline ────────────────────────────────────────────────────────────
def embed_pdf(pdf_path: Path, force: bool = False, start_page: int = 1, end_page: int = None, embedder_type: str = "local"):
    embed_name = LOCAL_JINA_MODEL if embedder_type == "local" else OPENROUTER_EMBED_MODEL
    
    print(f"\n{'='*60}")
    print(f"  STUD RAG Embedding Pipeline v3")
    print(f"  PDF    : {pdf_path.name}")
    print(f"  Pages  : {start_page} to {end_page or 'End'}")
    print(f"  Chunker: SemanticChunker ({SEMANTIC_EMBEDDING_MODEL}) [cross-page]")
    print(f"  Embed  : {embed_name} [with contextual headers]")
    print(f"  Store  : {STORE_PATH}")
    print(f"{'='*60}\n")

    STORE_PATH.mkdir(parents=True, exist_ok=True)
    
    ef = get_embedding_function(embedder_type, api_key=OPENROUTER_API_KEY)
    client = chromadb.PersistentClient(path=str(STORE_PATH))
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )

    if not force:
        existing = collection.get(where={"source": pdf_path.name}, limit=1)
        if existing["ids"]:
            count = collection.get(where={"source": pdf_path.name})
            print(f"'{pdf_path.name}' sudah ada ({len(count['ids'])} chunks).")
            print(f"Gunakan --force untuk re-embed ulang.\n")
            return
    else:
        try:
            collection.delete(where={"source": pdf_path.name})
            print(f"Data lama '{pdf_path.name}' berhasil dihapus (reset).")
        except Exception:
            pass

    # Step 1: Parse PDF + TOC
    pages, page_map = extract_text_with_pymupdf(pdf_path, start_page, end_page)
    if not pages:
        print("Tidak ada konten yang bisa diekstrak.")
        return

    # Step 2: Cross-page semantic chunking
    chunks = chunk_with_semantic(pages, page_map)
    if not chunks:
        print("Tidak ada chunk yang dihasilkan.")
        return

    avg_tokens = sum(c["tokens"] for c in chunks) / len(chunks)
    print(f"\n  Statistik chunk:")
    print(f"  - Total chunks  : {len(chunks)}")
    print(f"  - Avg tokens    : {avg_tokens:.0f} token/chunk")
    print(f"  - Min tokens    : {min(c['tokens'] for c in chunks)}")
    print(f"  - Max tokens    : {max(c['tokens'] for c in chunks)}")

    with open("chunk_debug.txt", "a", encoding="utf-8") as f:
        for i, chunk in enumerate(chunks):
            f.write(f"=== CHUNK {i} ===\n")
            f.write(f"Tokens : {chunk['tokens']}\n")
            f.write(f"page   : {chunk['page']}\n")
            f.write(f"Chapter: {chunk.get('chapter', '-')}\n")
            f.write(f"Section: {chunk.get('section', '-')}\n")
            f.write(f"\n{chunk['text']}\n\n")

    input("Press Enter to continue...")

    # Step 3: Embed dengan contextual header + simpan dengan metadata kaya
    embed_and_store(chunks, pdf_path.name, collection, ef, embedder_type)

    print(f"\n{'='*60}")
    print(f"  Embedding selesai!")
    print(f"  Total chunks : {len(chunks)}")
    print(f"  Collection   : {COLLECTION_NAME}")
    print(f"  Siap untuk query.py")
    print(f"{'='*60}\n")


# ─── Entry Point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Embed PDF buku referensi ke ChromaDB menggunakan Nemotron"
    )
    parser.add_argument("--pdf",        required=True,            help="Path ke PDF")
    parser.add_argument("--force",      action="store_true",      help="Paksa re-embed ulang")
    parser.add_argument("--start-page", type=int, default=1,      help="Halaman mulai")
    parser.add_argument("--end-page",   type=int, default=None,   help="Halaman akhir")
    parser.add_argument("--embedder",   type=str, choices=["local", "openrouter"], default="local", help="Pilih embedder (local/openrouter)")
    args = parser.parse_args()

    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        print(f"File tidak ditemukan: {pdf_path}")
        sys.exit(1)

    embed_pdf(pdf_path, force=args.force, start_page=args.start_page, end_page=args.end_page, embedder_type=args.embedder)