"""Pencarian sumber hybrid tanpa embedding.

Lapisan, dari yang paling dipercaya:
  1. Buku PDF di references/ (opsional) — BM25, lengkap dengan nomor halaman & bab
  2. Wikipedia — ringkasan konsep
  3. OpenAlex — abstrak karya ilmiah

Semua lapisan boleh gagal/kosong: penulis lalu memakai pengetahuannya sendiri dan slide tampil
tanpa sitasi. Judul, halaman, dan URL selalu berasal dari sumber, tidak pernah dari LLM.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import requests

ROOT = Path(__file__).parents[2]
REFERENCES_DIR = Path(os.environ.get("STUD_REFERENCES_DIR", ROOT / "references"))
CACHE_DIR = Path(os.environ.get("STUD_CACHE_DIR", ROOT / ".cache" / "sources"))
OPEN_BOOKS = REFERENCES_DIR / "open_books.json"
CHUNK_CHARS = 900
WEB_TIMEOUT = 15
_UA = {"User-Agent": "STUD-flow/0.2 (educational slide generator)"}
_INDEX_VERSION = 2

_STOP = set(
    "the of and to in is that for on with as are by be this it from or an at which we can has have was were not "
    "how what does do why yang dan di ke dari untuk pada dengan ini itu adalah dalam sebagai oleh atau juga akan "
    "dapat para suatu apa bagaimana mengapa".split()
)
_SKIP_CHAPTERS = re.compile(
    r"^(contents|table of contents|copyright|preface|acknowledg\w*|index|bibliography|references|cover|daftar isi)\b", re.I
)


@dataclass
class Passage:
    title: str
    text: str
    locator: str = ""
    url: str = ""


# ── Teks & BM25 ───────────────────────────────────────────────────────────────
def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-zA-ZÀ-ÿ0-9]{2,}", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words if w not in _STOP]


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(tokenize(d)) for d in docs]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = (sum(self.len) / len(docs) if docs else 0) or 1
        self.df = Counter(t for tf in self.tf for t in tf)

    def rank(self, query: str) -> list[tuple[float, int]]:
        """(skor, indeks) menurun; dokumen tanpa kata cocok tidak ikut."""
        q, n = set(tokenize(query)), len(self.tf)
        out = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for t in q:
                if t in tf:
                    idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    s += idf * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            if s > 0:
                out.append((s, i))
        return sorted(out, reverse=True)

    def mentions(self, i: int, term: str) -> bool:
        toks = tokenize(term)
        return bool(toks) and all(t in self.tf[i] for t in toks)


# ── Lapisan 1: buku lokal ─────────────────────────────────────────────────────
def _open_books() -> list[dict]:
    try:
        return json.loads(OPEN_BOOKS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _split(text: str, size: int = CHUNK_CHARS) -> list[str]:
    text = re.sub(r"-\n(?=[a-z])", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    chunks, cur = [], ""
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if cur and len(cur) + len(sent) > size:
            chunks.append(cur)
            cur = ""
        cur = f"{cur} {sent}".strip()
    if cur:
        chunks.append(cur)
    # Baris "Judul . . . . 61" berasal dari halaman daftar isi, bukan materi
    return [c for c in chunks if len(c) > 80 and c.count(". .") < 4]


def _read_pdf(path: Path) -> dict:
    import fitz  # PyMuPDF

    with fitz.open(str(path)) as doc:
        toc = sorted(doc.get_toc(), key=lambda x: x[2])
        chunks, pos, stack = [], 0, []  # stack: [(level, judul)] posisi TOC saat ini
        for page_no, page in enumerate(doc, 1):
            while pos < len(toc) and toc[pos][2] <= page_no:
                level, title, _ = toc[pos]
                stack = [s for s in stack if s[0] < level] + [(level, title)]
                pos += 1
            if stack and _SKIP_CHAPTERS.match(stack[0][1]):
                continue
            section = stack[-1][1] if stack else ""
            chunks += [{"page": page_no, "section": section, "text": t} for t in _split(page.get_text("text"))]
        meta_title = (doc.metadata or {}).get("title") or ""
    return {"title": meta_title.strip(), "toc": toc, "chunks": chunks}


def _load_pdf(path: Path) -> dict:
    st = path.stat()
    key = hashlib.sha1(f"{_INDEX_VERSION}|{path.name}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()
    cache = CACHE_DIR / f"{key}.json"
    try:
        return json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    data = _read_pdf(path)
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return data


class Library:
    """Semua PDF di references/, diindeks BM25 di memori."""

    def __init__(self, directory: Path):
        known = {b["file"]: b for b in _open_books()}
        self.books, self.rows = [], []
        for path in sorted(directory.glob("*.pdf")):
            try:
                data = _load_pdf(path)
            except Exception as e:  # noqa: BLE001 - satu PDF rusak tidak boleh mematikan pipeline
                print(f"  ⚠ Gagal membaca {path.name}: {e}")
                continue
            info = known.get(path.name, {})
            title = info.get("title") or data["title"] or path.stem
            self.books.append((title, data["toc"]))
            self.rows += [(title, info.get("url", ""), c) for c in data["chunks"]]
        self.index = BM25([f"{c['section']} {c['text']}" for _, _, c in self.rows])

    def search(self, query: str, k: int, terms: list[str] | None = None) -> list[Passage]:
        """`terms` diisi = hanya potongan yang memuat minimal satu istilah utuh (saring yang tak relevan)."""
        out = []
        for _, i in self.index.rank(query):
            if terms and not any(self.index.mentions(i, t) for t in terms):
                continue
            title, url, c = self.rows[i]
            locator = f"hal. {c['page']}" + (f", {c['section']}" if c["section"] else "")
            out.append(Passage(title, c["text"], locator, url))
            if len(out) == k:
                break
        return out

    def outline(self, max_depth: int = 2, max_lines: int = 250) -> str:
        parts = []
        for title, toc in self.books:
            lines = [f"{'  ' * (lv - 1)}- {t} (hal. {p})" for lv, t, p in toc
                     if lv <= max_depth and not _SKIP_CHAPTERS.match(t)]
            if lines:
                parts.append("\n".join([f"[{title}]", *lines[:max_lines]]))
        return "\n\n".join(parts)


_library: Library | None = None
_lock = threading.Lock()


def library() -> Library:
    global _library
    with _lock:
        if _library is None:
            _library = Library(REFERENCES_DIR)
    return _library


# ── Lapisan 2 & 3: web terbuka ────────────────────────────────────────────────
def _get_json(url: str, params: dict) -> dict:
    """GET JSON dengan cache disk dan coba ulang. Gagal = {} (tidak pernah melempar)."""
    key = hashlib.sha1(json.dumps([url, sorted(params.items())]).encode()).hexdigest()
    cache = CACHE_DIR / f"web-{key}.json"
    try:
        return json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, headers=_UA, timeout=WEB_TIMEOUT)
            if r.status_code == 200:
                data = r.json()
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                return data
            if r.status_code != 429 and r.status_code < 500:
                return {}
        except (requests.RequestException, ValueError, OSError):
            pass
        if attempt < 2:
            time.sleep(2 ** (attempt + 1))
    return {}


def _relevant(title: str, terms: list[str]) -> bool:
    have = set(tokenize(title))
    return any(toks and set(toks) <= have for toks in map(tokenize, terms))


def search_wikipedia(terms: list[str], lang: str = "en") -> list[Passage]:
    data = _get_json(f"https://{lang}.wikipedia.org/w/api.php", {
        "action": "query", "generator": "search", "gsrsearch": terms[0], "gsrlimit": 3,
        "prop": "extracts|info", "exintro": 1, "explaintext": 1, "exlimit": 3, "inprop": "url", "format": "json",
    })
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    return [
        Passage(f"Wikipedia: {p['title']}", p["extract"][:CHUNK_CHARS], url=p.get("fullurl", ""))
        for p in pages if p.get("extract") and _relevant(p["title"], terms)
    ][:1]


def _abstract(inverted: dict | None) -> str:
    words = sorted((pos, w) for w, positions in (inverted or {}).items() for pos in positions)
    return " ".join(w for _, w in words)


def search_openalex(terms: list[str], k: int = 1) -> list[Passage]:
    data = _get_json("https://api.openalex.org/works", {
        "search": f'"{terms[0]}"', "filter": "has_abstract:true", "per-page": 15,
        "select": "title,publication_year,doi,id,authorships,abstract_inverted_index",
    })
    out = []
    for w in data.get("results", []):
        if not w.get("title") or not _relevant(w["title"], terms):
            continue
        names = [a["author"]["display_name"] for a in w.get("authorships", []) if a.get("author")]
        who = (names[0] + (" dkk." if len(names) > 1 else "")) if names else "Anonim"
        out.append(Passage(w["title"], _abstract(w.get("abstract_inverted_index"))[:CHUNK_CHARS],
                           f"{who}, {w.get('publication_year')}", w.get("doi") or w.get("id", "")))
        if len(out) == k:
            break
    return out


# ── API utama ─────────────────────────────────────────────────────────────────
def web_enabled() -> bool:
    return os.environ.get("STUD_WEB_SOURCES", "1") != "0"


def gather(terms: list[str], context: str = "", k_books: int = 3) -> list[Passage]:
    """Sumber untuk satu konsep. `terms` = istilah pencarian (Inggris lebih dulu)."""
    terms = [t for t in dict.fromkeys(t.strip() for t in terms) if tokenize(t)]
    if not terms:
        return []
    found = library().search(" ".join(terms) + " " + context, k_books, terms)
    if web_enabled():
        found += search_wikipedia(terms)
        if len(found) < 3:
            found += search_openalex(terms, k=3 - len(found))
    return [p for p in found if p.text]


def format_passages(passages: list[Passage]) -> str:
    """Blok kutipan ber-ID untuk prompt."""
    if not passages:
        return "(tidak ada sumber yang ditemukan)"
    return "\n\n".join(
        f"[S{i}] {p.title}{f' ({p.locator})' if p.locator else ''}\n{p.text}" for i, p in enumerate(passages, 1)
    )


# ── CLI: unduh buku terbuka ───────────────────────────────────────────────────
def fetch_open_books() -> None:
    for book in _open_books():
        dest = REFERENCES_DIR / book["file"]
        if dest.exists():
            print(f"  sudah ada: {dest.name}")
            continue
        r = requests.get(book["pdf"], headers=_UA, timeout=120)
        r.raise_for_status()
        if not r.content.startswith(b"%PDF-"):
            sys.exit(f"Bukan PDF: {book['pdf']}")
        dest.write_bytes(r.content)
        print(f"  diunduh: {dest.name} — {book['title']} ({book['license']})")


if __name__ == "__main__":
    fetch_open_books()
