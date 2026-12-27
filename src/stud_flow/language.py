"""Deteksi bahasa mata kuliah (Indonesia / Inggris) dengan mencocokkan KATA utuh."""
from __future__ import annotations

import re

INDONESIAN, ENGLISH = "Bahasa Indonesia", "English"

_ID = set(
    "yang dan di ke dari untuk pada dengan ini itu adalah dalam sebagai oleh atau juga akan dapat para suatu "
    "serta bagaimana secara mata kuliah kursus dasar pengantar jaringan komputer belajar pembelajaran materi "
    "sistem ilmu mengenai tentang membahas mahasiswa pemrograman bilangan persamaan hukum ekonomi".split()
)
_EN = set(
    "the of and to in a an is are that for on with as by this it from or how what introduction course covers "
    "basic basics fundamentals principles students learn learning systems science programming advanced".split()
)


def detect_language(*texts: str) -> str:
    words = re.findall(r"[a-z]+", " ".join(texts).lower())
    n_id = sum(w in _ID for w in words)
    n_en = sum(w in _EN for w in words)
    return INDONESIAN if n_id > n_en else ENGLISH
