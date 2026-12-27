# Buku referensi

Taruh PDF di folder ini. Buku dibaca otomatis saat materi dibuat, tanpa langkah embedding, dan indeksnya disimpan di `.cache/`. Tanpa buku pun STUD tetap jalan dengan Wikipedia dan OpenAlex.

- PDF dan EPUB **tidak** di-commit (hak cipta). EPUB belum dibaca.
- PDF harus punya teks; hasil scan perlu di-OCR dulu.
- Buku berlisensi terbuka didaftarkan di `open_books.json` dan diunduh dengan:

```bash
uv run fetch-books
```

Cara ini juga yang dipakai saat coding di cloud, karena PDF di laptop tidak ikut ter-clone.

## Retrieval vektor (opsional, versi skripsi)

```bash
uv sync --extra vector
uv run python scripts/embed.py --pdf references/buku.pdf
uv run python scripts/query.py
```
