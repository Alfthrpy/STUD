# STUD

STUD memecah satu mata kuliah menjadi pohon konsep, lalu menulis materi untuk tiap konsep: penjelasan, diagram, contoh, sumber, dan kuis. Hasilnya dibaca lewat web, dan tiap mata kuliah serta tiap konsep punya alamat sendiri.

## Mulai

Butuh Python 3.10–3.13, [uv](https://docs.astral.sh/uv/), dan API key [OpenRouter](https://openrouter.ai/keys).

```bash
uv sync
cp .env.example .env      # isi OPENROUTER_API_KEY
uv run stud-web           # http://localhost:8000
```

Isi topik di halaman utama. Pohonnya muncul lebih dulu, lalu materi menyusul satu per satu dan sudah bisa dibaca sambil sisanya ditulis.

Lewat terminal:

```bash
uv run kickoff                      # contoh: Algoritma dan Struktur Data
uv run kickoff mata_kuliah.json     # course_name, course_description, course_language, max_concepts
uv run kickoff --slug <slug>        # lanjutkan run yang terputus
```

## Alamat

| Alamat | Isi |
|---|---|
| `/` | Semua pohon dan formulir pembuatan |
| `/c/{slug}` | Pohon konsep satu mata kuliah |
| `/c/{slug}/{konsep}` | Materi satu konsep |
| `/c/{slug}/pengantar` | Pengantar mata kuliah |
| `/api/courses`, `/api/courses/{slug}` | Data JSON |
| `/api/courses/{slug}/export` | Unduh sebagai satu berkas HTML |
| `/api/docs` | Dokumentasi API |

Hasil disimpan di `output/courses/<slug>.json`. Hasil versi lama bisa dimasukkan dengan `uv run stud-import output/<nama>_result.json`.

### Kalau servernya publik

Membuat materi memakai saldo OpenRouter pemilik server. Karena itu:

- `stud-web` hanya mendengarkan di `127.0.0.1` kecuali `STUD_WEB_HOST` diubah.
- Di alamat selain lokal, pembuatan materi mati sampai `STUD_ADMIN_TOKEN` diatur. Membaca tetap terbuka untuk semua orang.
- Untuk hosting: `uvicorn --factory stud_flow.web:app --host 0.0.0.0`. Pakai **satu** proses worker dan disk yang tidak hilang saat restart untuk folder `output/`.

## Cara kerja

```
mata kuliah ─► DecompositionCrew ─► pohon konsep ─► CourseIntroCrew ─► pengantar
                                         │
                                         └─► tiap konsep (3 sekaligus):
                                             sumber ─► SlideFramingCrew ⟲ audit ─► SlideContentCrew
```

Kode, bukan LLM, yang menangani hal-hal yang bisa dihitung (`checks.py`): graf bebas siklus, skor aturan audit yang bisa dihitung, dan sitasi, gambar, atau kuis yang tidak sah dibuang.

**Sumber (hybrid, tanpa embedding).** Untuk tiap konsep dicari kutipan dari PDF di `references/` (BM25, per halaman), lalu Wikipedia dan OpenAlex. Buku tidak wajib. Lihat [references/README.md](references/README.md).

**Tata letak.** LLM mengisi data terstruktur (langkah, tabel perbandingan, kode, diagram), bukan HTML. Viewer memilih susunan halaman dari isi yang tersedia dan lebar layar. Pohon digambar dari graf prasyarat: bercabang ke samping di layar lebar, menjadi daftar bercabang di layar sempit.

## Pengaturan

Semua lewat `.env`; daftar lengkap di `.env.example`. Yang paling sering dipakai: `STUD_MODEL`, `STUD_WORKERS`, `MAX_FRAMING_RETRIES`, `STUD_ADMIN_TOKEN`.

## Pengembangan

```bash
uv run pytest             # tanpa jaringan dan tanpa LLM
```

Retrieval vektor versi skripsi (ChromaDB) masih ada: `uv sync --extra vector`, lalu `STUD_RETRIEVER=vector`.
