"""
toc_tool.py — Table of Contents Search Tool
============================================
Alat ini membaca Daftar Isi (TOC) dari buku referensi PDF menggunakan PyMuPDF.
Digunakan oleh Decomposition/Planning Crew agar urutan materi mengikuti
struktur pedagogis asli buku — bukan struktur yang dikarang agent sendiri.

Cara Kerja:
  - Baca metadata TOC bawaan PDF (bookmarks/outline) via fitz.get_toc()
  - Filter entri yang relevan dengan keyword yang diberikan
  - Sertakan sub-bab di bawah entri yang cocok

Catatan:
  - Hanya berfungsi pada PDF yang memiliki bookmark digital (bukan scan)
  - Untuk detail konten, gunakan RAGSearchTool — bukan tool ini
"""

from pathlib import Path
from typing import Type

import fitz  # PyMuPDF
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# ─── Konfigurasi ──────────────────────────────────────────────────────────────
_REFERENCES_DIR = Path(__file__).parents[3] / "references"


# ─── Helper ───────────────────────────────────────────────────────────────────
def _format_toc_entry(level: int, title: str, page: int, is_match: bool) -> str:
    indent = "  " * (level - 1)
    marker = "▶" if is_match else "◦"
    return f"{indent}{marker} {title} (hal. {page})"


def _search_toc(toc: list, keyword: str, max_depth: int) -> list[tuple]:
    """
    Cari entri TOC yang mengandung keyword, beserta sub-entri di bawahnya.
    Kembalikan list of (level, title, page, is_match).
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

        # Sertakan sub-entri langsung di bawah entri yang cocok
        for j in range(i + 1, min(i + 20, len(toc))):
            sub_level, sub_title, sub_page = toc[j]
            if sub_level <= level:
                break  # Sudah keluar dari scope bab ini
            if sub_level > max_depth:
                continue
            sub_key = (sub_level, sub_title, sub_page)
            if sub_key not in seen:
                seen.add(sub_key)
                matched.append((sub_level, sub_title, sub_page, False))

    return matched


# ─── Input Schema ─────────────────────────────────────────────────────────────
class TOCSearchInput(BaseModel):
    """Input schema untuk TOCSearchTool."""

    topic_keyword: str = Field(
        ...,
        description=(
            "Kata kunci topik yang ingin dicari di Daftar Isi buku referensi. "
            "Contoh: 'sorting', 'graph', 'dynamic programming', 'quicksort'. "
            "Gunakan kata kunci tunggal atau frasa singkat, bukan kalimat panjang."
        ),
    )
    max_depth: int = Field(
        default=3,
        description="Kedalaman hierarki TOC (1=Bab saja, 2=Sub-bab, 3=Sub-sub-bab).",
    )


# ─── Tool Class ───────────────────────────────────────────────────────────────
class TOCSearchTool(BaseTool):
    """
    Mencari bagian Daftar Isi (TOC) buku referensi yang relevan dengan topik tertentu.

    Gunakan tool ini di AWAL proses perencanaan materi untuk mendapatkan:
    - Urutan pedagogis yang benar dari buku referensi
    - Nomor halaman setiap bab sebagai acuan untuk RAGSearchTool
    - Hierarki konsep (Bab → Sub-Bab → Sub-Sub-Bab)

    JANGAN gunakan untuk mencari penjelasan detail konten.
    Gunakan RAGSearchTool untuk mengambil isi materi.
    """

    name: str = "Search Textbook Table of Contents"
    description: str = (
        "Cari bagian Daftar Isi (Table of Contents) dari buku referensi berdasarkan kata kunci topik. "
        "Gunakan ini PERTAMA KALI saat merencanakan materi untuk mengetahui urutan bab dan halaman. "
        "Input: kata kunci topik (contoh: 'sorting algorithms'). "
        "Output: daftar bab dan sub-bab yang relevan beserta nomor halaman."
    )
    args_schema: Type[BaseModel] = TOCSearchInput

    def _run(self, topic_keyword: str, max_depth: int = 3) -> str:
        if not _REFERENCES_DIR.exists():
            return (
                f"[ERROR] Folder references/ tidak ditemukan di {_REFERENCES_DIR}. "
                "Pastikan buku referensi sudah diletakkan di folder references/."
            )

        pdf_files = list(_REFERENCES_DIR.glob("*.pdf"))
        if not pdf_files:
            return "[ERROR] Tidak ada file PDF di folder references/."

        all_results = []

        for pdf_path in pdf_files:
            try:
                doc = fitz.open(str(pdf_path))
                toc = doc.get_toc()
                doc.close()
            except Exception as e:
                all_results.append(f"[{pdf_path.name}] ❌ Gagal membaca TOC: {e}")
                continue

            if not toc:
                all_results.append(
                    f"[{pdf_path.name}] ⚠️  PDF ini tidak memiliki bookmark TOC digital."
                )
                continue

            matched = _search_toc(toc, topic_keyword, max_depth)

            if not matched:
                # Fallback: tampilkan bab-bab utama sebagai panduan navigasi
                top_chapters = [
                    f"  Bab {i+1}: {t} (hal. {p})"
                    for i, (l, t, p) in enumerate(toc)
                    if l == 1
                ]
                all_results.append(
                    f"[{pdf_path.name}] Tidak ada bab yang cocok dengan '{topic_keyword}'.\n"
                    f"Daftar Bab Utama:\n" + "\n".join(top_chapters)
                )
                continue

            lines = [f"📚 [{pdf_path.name}] — Bagian TOC relevan untuk '{topic_keyword}':\n"]
            lines.extend(_format_toc_entry(l, t, p, m) for l, t, p, m in matched)
            all_results.append("\n".join(lines))

        return "\n\n".join(all_results) if all_results else (
            f"Tidak ditemukan bagian yang relevan dengan '{topic_keyword}'."
        )
