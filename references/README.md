# Folder Referensi Buku

Taruh PDF buku referensi di sini sebelum menjalankan `embed.py`.

- File `.pdf` dan `.epub` dikecualikan dari Git (lihat `.gitignore`)
- Folder ini sendiri tetap di-track agar strukturnya terjaga

## Cara Pakai

```bash
# 1. Taruh PDF di folder ini, misal: references/my_book.pdf

# 2. Jalankan embedding (satu kali per buku)
uv run python scripts/ir/embed.py --pdf references/my_book.pdf

# 3. Uji akurasi RAG secara interaktif
uv run python scripts/ir/query.py

# 4. Re-embed jika konten buku diupdate
uv run python scripts/ir/embed.py --pdf references/my_book.pdf --force
```
