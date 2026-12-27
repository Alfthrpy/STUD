"""Ekspor satu mata kuliah menjadi satu berkas HTML yang bisa dibuka tanpa server.

    python -m stud_flow.exporter <slug>
    python -m stud_flow.exporter output/<nama>_result.json [tujuan.html]
    python -m stud_flow.exporter --katalog situs/index.html     # semua materi yang sudah selesai
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from stud_flow import store
from stud_flow.view import build_view, catalog_row
from stud_flow.web import render_page


def write_viewer(course: dict, dest: str | Path) -> Path:
    view = build_view(course)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render_page(view["name"], view), encoding="utf-8")
    return dest


def export_course(slug: str) -> Path:
    course = store.load(slug)
    if course is None:
        raise FileNotFoundError(f"tidak ada mata kuliah dengan slug {slug!r}")
    return write_viewer(course, store.courses_dir().parent / f"{slug}.html")


def write_catalog(dest: str | Path) -> Path:
    """Seluruh katalog sebagai satu halaman; bisa ditaruh di hosting statis mana pun."""
    done = [c for c in store.all_courses() if c.get("status") == "done"]
    page = render_page("STUD", {"rows": [catalog_row(c) for c in done], "courses": [build_view(c) for c in done]})
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(page, encoding="utf-8")
    return dest


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "--katalog":
        print(write_catalog(sys.argv[2] if len(sys.argv) > 2 else "output/katalog.html"))
        return
    if not sys.argv[1].endswith(".json"):
        print(export_course(sys.argv[1]))
        return
    src = Path(sys.argv[1])
    course = {"slug": store.slugify(src.stem), **json.loads(src.read_text(encoding="utf-8"))}
    print(write_viewer(course, sys.argv[2] if len(sys.argv) > 2 else src.with_suffix(".html")))


if __name__ == "__main__":
    main()
