# STUD

STUD memecah satu mata kuliah menjadi pohon konsep, lalu menulis materi interaktif untuk tiap konsep: 7 sampai 9 kartu pendek, satu ide per layar, tebak dulu baru dijelaskan. Hasilnya dibuka lewat web sebagai peta yang bisa digeser, dan tiap mata kuliah serta tiap konsep punya alamat sendiri.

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
| `/` | Semua peta dan formulir pembuatan |
| `/c/{slug}` | Peta konsep satu mata kuliah |
| `/c/{slug}/{konsep}` | Materi satu konsep |
| `/api/courses`, `/api/courses/{slug}` | Data JSON |
| `/api/courses/{slug}/export` | Unduh sebagai satu berkas HTML |
| `/api/docs` | Dokumentasi API |

Hasil disimpan di `output/courses/<slug>.json`. Hasil versi lama bisa dimasukkan dengan `uv run stud-import output/<nama>_result.json`.

### Kalau servernya publik

Membuat materi memakai saldo OpenRouter pemilik server. Karena itu:

- `stud-web` hanya mendengarkan di `127.0.0.1` kecuali `STUD_WEB_HOST` diubah.
- Di alamat selain lokal, pembuatan materi mati sampai `STUD_ADMIN_TOKEN` diatur. Membaca tetap terbuka untuk semua orang.
- Untuk hosting: `uvicorn --factory stud_flow.web:app --host 0.0.0.0`. Pakai **satu** proses worker dan disk yang tidak hilang saat restart untuk folder `output/`.

### Katalog

Materi yang sudah selesai dan layak dibagikan disalin ke `src/stud_flow/catalog/`, lalu di-commit:

```bash
uv run stud-catalog <slug>
```

Kalau cuma ingin orang lain bisa membaca, tidak perlu server: satu berkas ini bisa ditaruh di GitHub Pages, Cloudflare Pages, atau hosting statis lain.

```bash
uv run python -m stud_flow.exporter --katalog situs/index.html
```

Isinya langsung tampil di halaman utama untuk semua orang, dikelompokkan per bidang ilmu, tanpa memakai saldo LLM. Baca dulu isinya sebelum dibagikan: pemeriksa otomatis menangkap banyak kesalahan, tapi tidak semuanya.

### Membuka untuk publik

`Dockerfile` siap dipakai di Hugging Face Spaces (Docker) atau hosting container lain. Isi ini sebagai *secret*, jangan di berkas:

| Nama | Isi |
| --- | --- |
| `OPENROUTER_API_KEY` | Buat key khusus untuk server ini dan pasang batas kredit di OpenRouter |
| `STUD_ADMIN_TOKEN` | Kata sandi panjang untuk masuk admin |
| `STUD_SECRET` | Teks acak panjang untuk menandatangani cookie |
| `HF_TOKEN` | Hanya bila memakai `STUD_BACKUP_DATASET` |

Pengamannya:

- API key hanya ada di server. Browser, hasil, dan pesan galat tidak pernah memuatnya.
- Tiap pengunjung dapat 3 peta, dibatasi lagi per alamat IP dan per hari untuk semua orang, masing-masing paling banyak 6 konsep. Menghapus cookie tidak menambah jatah hari itu di luar batas IP dan harian.
- Topik disaring sebelum pipeline jalan, dan baru muncul di katalog setelah lolos.
- Admin bisa menarik peta dari katalog dengan tombol *Sembunyikan*.

Tidak ada pembatas yang kebal. Batas kredit di OpenRouter adalah pagar terakhir, jadi jangan dilewatkan.

## Cara kerja

```
mata kuliah ─► DecompositionCrew ─► pohon konsep
                                         │
                                         └─► tiap konsep (3 sekaligus):
                                             sumber ─► SlideFramingCrew ⟲ audit ─► SlideContentCrew
```

Kode, bukan LLM, yang menangani hal-hal yang bisa dihitung (`checks.py`): graf bebas siklus, skor aturan audit yang bisa dihitung, dan sitasi, gambar, atau kartu yang tidak sah dibuang.

**Sumber (hybrid, tanpa embedding).** Untuk tiap konsep dicari kutipan dari PDF di `references/` (BM25, per halaman), lalu Wikipedia dan OpenAlex. Buku tidak wajib. Lihat [references/README.md](references/README.md).

**Kartu, bukan esai.** LLM memilih jenis kartu dan mengisi datanya (`models/lesson_models.py`); gambar dan interaksinya digambar oleh viewer, jadi tidak ada HTML atau kode dari LLM yang dijalankan.

| Jenis | Isinya |
|---|---|
| `choice`, `order`, `match` | menebak, mengurutkan, memasangkan; yang salah muncul lagi di akhir |
| `cells`, `flow`, `code` | deret kotak, graf kecil, atau kode yang berubah langkah demi langkah |
| `chart` | batang yang bergerak saat digeser |
| `compare`, `image`, `say` | tabel, foto, satu kalimat inti |

Kartu yang datanya tidak lengkap dibuang. Agen pemeriksa lalu mengerjakan ulang tiap soal dan membuang kartu yang salah; penulis diminta memperbaiki satu kali. Untuk jenis baru: tambah di `CardType`, `card_problem()`, prompt `slide_content_crew/config/tasks.yaml`, dan `DRAW` di `app.js`.

**Peta.** Digambar dari graf prasyarat: mendatar di layar lebar, bertingkat ke bawah di HP. Tidak ada konsep yang dikunci. Kemajuan disimpan di browser masing-masing.

## Pengaturan

Semua lewat `.env`; daftar lengkap di `.env.example`. Yang paling sering dipakai: `STUD_MODEL`, `STUD_WORKERS`, `MAX_FRAMING_RETRIES`, `STUD_ADMIN_TOKEN`.

## Pengembangan

```bash
uv run pytest             # tanpa jaringan dan tanpa LLM
```

Retrieval vektor versi skripsi (ChromaDB) masih ada: `uv sync --extra vector`, lalu `STUD_RETRIEVER=vector`.
