"""Penyimpanan hasil: satu mata kuliah = satu berkas JSON di output/courses/<slug>.json.

Berkas ditulis bertahap selama pipeline jalan, jadi web bisa menampilkan pohon lebih dulu dan
run yang terputus bisa dilanjutkan dari konsep terakhir.

`catalog/` di dalam paket berisi materi yang ikut dibagikan bersama kode dan hanya dibaca. Berkas
dengan slug yang sama di output/ didahulukan.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ACTIVE = ("queued", "running")
CATALOG = Path(__file__).parent / "catalog"
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def courses_dir() -> Path:
    return Path(os.environ.get("STUD_OUTPUT_DIR", "output")) / "courses"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80].strip("-")


def _path(slug: str) -> Path:
    if not _SLUG.match(slug):
        raise ValueError(f"slug tidak sah: {slug!r}")
    return courses_dir() / f"{slug}.json"


def load(slug: str) -> dict | None:
    for folder in (courses_dir(), CATALOG):
        try:
            return json.loads((folder / _path(slug).name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def save(course: dict) -> None:
    """Tulis atomik supaya pembaca tidak pernah melihat berkas setengah jadi."""
    path = _path(course["slug"])
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    course.setdefault("created_at", now)
    course["updated_at"] = now
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(course, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def create(inputs: dict, status: str = "queued") -> dict:
    """Daftarkan mata kuliah baru dengan slug unik."""
    base = slugify(inputs["course_name"]) or "materi"
    slug, n = base, 2
    while _path(slug).exists() or (CATALOG / f"{slug}.json").exists():
        slug, n = f"{base}-{n}", n + 1
    course = {"slug": slug, "status": status, "message": "", **inputs}
    save(course)
    return course


def all_courses() -> list[dict]:
    """Terbaru dulu."""
    slugs = {p.stem for folder in (CATALOG, courses_dir()) for p in folder.glob("*.json")}
    found = [c for slug in slugs if (c := load(slug))]
    return sorted(found, key=lambda c: c.get("created_at", ""), reverse=True)


def import_result(path: str) -> str:
    """Masukkan *_result.json versi lama ke perpustakaan web."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    data.pop("slug", None)
    return create(data, status="done")["slug"]


def add_to_catalog(slug: str) -> Path:
    """Salin materi yang sudah selesai ke katalog bawaan, supaya ikut ter-commit dan ter-deploy."""
    course = load(slug)
    if not course or course.get("status") != "done":
        raise ValueError(f"{slug!r} belum selesai atau tidak ada")
    CATALOG.mkdir(exist_ok=True)
    course = {k: v for k, v in course.items() if k not in ("owner", "public", "hidden")}
    dest = CATALOG / f"{slug}.json"
    dest.write_text(json.dumps(course, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return dest


def catalog_main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Penggunaan: stud-catalog <slug> ...")
    for slug in sys.argv[1:]:
        print(f"  {slug} -> {add_to_catalog(slug)}")


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Penggunaan: stud-import output/<nama>_result.json ...")
    for p in sys.argv[1:]:
        print(f"  {p} -> /c/{import_result(p)}")


if __name__ == "__main__":
    main()
