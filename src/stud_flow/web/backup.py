"""Cadangan output/ ke dataset Hugging Face privat, untuk hosting yang disknya terhapus saat restart.

Aktif bila STUD_BACKUP_DATASET (misalnya "nama/stud-data") dan HF_TOKEN diisi. Yang dicadangkan hanya
materi dan hitungan jatah; log dan kunci cookie tidak.
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

PATTERNS = ["courses/*.json", "usage.json"]
INTERVAL = 60


def start(folder: Path) -> None:
    """Pulihkan lalu cadangkan tiap menit. Gagal memulihkan = server tidak jalan, supaya cadangan tidak tertimpa kosong."""
    repo = os.environ.get("STUD_BACKUP_DATASET", "")
    if not repo or not os.environ.get("HF_TOKEN"):
        return
    from huggingface_hub import HfApi

    api = HfApi(token=os.environ["HF_TOKEN"])
    if not api.repo_info(repo, repo_type="dataset").private:
        raise SystemExit(f"Dataset {repo} harus privat.")
    folder.mkdir(parents=True, exist_ok=True)
    api.snapshot_download(repo, repo_type="dataset", local_dir=folder, allow_patterns=PATTERNS)
    threading.Thread(target=_loop, args=(api, repo, folder, stamp(folder)), daemon=True).start()


def stamp(folder: Path) -> dict[str, int]:
    return {str(p): p.stat().st_mtime_ns for pattern in PATTERNS for p in folder.glob(pattern)}


def _loop(api: object, repo: str, folder: Path, saved: dict[str, int]) -> None:
    tick = threading.Event()
    while not tick.wait(INTERVAL):
        saved = push(api, repo, folder, saved)


def push(api: object, repo: str, folder: Path, saved: dict[str, int]) -> dict[str, int]:
    """Unggah bila ada yang berubah; kembalikan keadaan yang sudah aman."""
    now = stamp(folder)
    if now == saved:
        return saved
    try:
        api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=folder, allow_patterns=PATTERNS,  # type: ignore[attr-defined]
                          commit_message="Cadangan otomatis")
        return now
    except Exception as e:  # noqa: BLE001 - jaringan bermacam-macam; dicoba lagi menit berikutnya
        print(f"cadangan gagal: {type(e).__name__}", file=sys.stderr)
        return saved
