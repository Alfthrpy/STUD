"""Web service STUD.

  /                          perpustakaan + formulir pembuatan
  /c/{slug}                  pohon konsep satu mata kuliah
  /c/{slug}/{concept_id}     materi satu konsep
  /api/courses[/{slug}]      data JSON
  /api/courses/{slug}/export unduhan satu berkas HTML

Membuat materi memakai saldo LLM pemilik server, jadi POST butuh STUD_ADMIN_TOKEN.
Tanpa token, POST hanya aktif bila server dijalankan `stud-web` di alamat loopback.
"""
from __future__ import annotations

import html
import json
import os
import queue
import secrets
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from stud_flow import store
from stud_flow.view import build_view

STATIC = Path(__file__).parent / "static"
MAX_QUEUE = 5


class CourseRequest(BaseModel):
    course_name: str = Field(min_length=3, max_length=120)
    course_description: str = Field(default="", max_length=2000)
    course_language: str = Field(default="", pattern="^(|Bahasa Indonesia|English)$")
    max_concepts: int = Field(default=0, ge=0, le=40)


class Worker:
    """Antrean satu per satu; tiap run adalah proses terpisah sehingga crash tidak menjatuhkan server."""

    def __init__(self) -> None:
        self.queue: queue.Queue[str] = queue.Queue()
        self._started = False
        self._lock = threading.Lock()

    def submit(self, slug: str) -> None:
        self.queue.put(slug)
        with self._lock:
            if not self._started:
                threading.Thread(target=self._loop, daemon=True).start()
                self._started = True

    def _loop(self) -> None:
        while True:
            self.run(self.queue.get())

    def run(self, slug: str) -> None:
        log = store.courses_dir().parent / "logs" / f"{slug}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("w", encoding="utf-8") as f:
            code = subprocess.call(
                [sys.executable, "-m", "stud_flow.main", "--slug", slug], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )
        course = store.load(slug)
        if course and course["status"] != "done":
            course.update(status="failed", message=course.get("message") or f"Proses berhenti (kode {code}).")
            store.save(course)


def render_page(title: str, embedded: dict | None = None) -> str:
    """Halaman viewer. `embedded` diisi = semua aset ditanam, bisa dibuka tanpa server."""
    page = (STATIC / "index.html").read_text(encoding="utf-8").replace("<title>STUD</title>", f"<title>{html.escape(title)}</title>")
    if embedded is None:
        return page
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    data = json.dumps(embedded, ensure_ascii=False).replace("<", "\\u003c")
    page = page.replace('<link rel="stylesheet" href="/static/app.css">', f"<style>{css}</style>")
    return page.replace(
        '<script src="/static/app.js"></script>', f"<script>window.STUD_DATA = {data};</script>\n<script>{js}</script>"
    )


def create_app(local: bool = False) -> FastAPI:
    app = FastAPI(title="STUD", docs_url="/api/docs", openapi_url="/api/openapi.json")
    if local:  # cegah DNS rebinding ke server lokal yang boleh membuat materi tanpa token
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    worker = app.state.worker = Worker()

    # Run yang ditinggal mati oleh server sebelumnya
    for c in store.all_courses():
        if c.get("status") in store.ACTIVE:
            c.update(status="failed", message="Server dimulai ulang saat materi dibuat. Bisa dilanjutkan.")
            store.save(c)

    def may_create(x_admin_token: str = Header(default="")) -> None:
        token = os.environ.get("STUD_ADMIN_TOKEN", "")
        if token:
            if not secrets.compare_digest(x_admin_token.encode(), token.encode()):
                raise HTTPException(401, "Token admin salah atau belum diisi.")
        elif not local:
            raise HTTPException(403, "Pembuatan materi dimatikan: STUD_ADMIN_TOKEN belum diatur di server.")

    def get_or_404(slug: str) -> dict:
        course = store.load(slug)
        if course is None:
            raise HTTPException(404, "Mata kuliah tidak ditemukan.")
        return course

    def check_capacity() -> None:
        if sum(c.get("status") in store.ACTIVE for c in store.all_courses()) >= MAX_QUEUE:
            raise HTTPException(429, "Antrean penuh. Coba lagi setelah salah satu selesai.")

    @app.get("/healthz")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/config")
    def config() -> dict:
        token = bool(os.environ.get("STUD_ADMIN_TOKEN"))
        return {"can_create": token or local, "needs_token": token}

    @app.get("/api/courses")
    def courses() -> list[dict]:
        rows = []
        for c in store.all_courses():
            tree = (c.get("concept_tree") or {}).get("verified_concept_tree", [])
            rows.append({
                "slug": c["slug"], "name": c["course_name"], "description": c.get("course_description", ""),
                "status": c.get("status", "done"), "message": c.get("message", ""),
                "total": len(tree), "ready": len(c.get("slide_decks") or []),
                "ready_ids": [d["concept_id"] for d in c.get("slide_decks") or []],
                "edges": [[x["id"], x.get("depends_on", [])] for x in tree],
            })
        return rows

    @app.get("/api/courses/{slug}")
    def course(slug: str) -> dict:
        return build_view(get_or_404(slug))

    @app.get("/api/courses/{slug}/export")
    def export(slug: str) -> HTMLResponse:
        view = build_view(get_or_404(slug))
        return HTMLResponse(render_page(view["name"], view),
                            headers={"Content-Disposition": f'attachment; filename="{slug}.html"'})

    @app.post("/api/courses", status_code=202, dependencies=[Depends(may_create)])
    def create(req: CourseRequest) -> dict:
        check_capacity()
        created = store.create(req.model_dump())
        worker.submit(created["slug"])
        return {"slug": created["slug"]}

    @app.post("/api/courses/{slug}/resume", status_code=202, dependencies=[Depends(may_create)])
    def resume(slug: str) -> dict:
        found = get_or_404(slug)
        if found["status"] != "failed":
            raise HTTPException(409, "Hanya materi yang terhenti yang bisa dilanjutkan.")
        check_capacity()
        found.update(status="queued", message="")
        store.save(found)
        worker.submit(slug)
        return {"slug": slug}

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return render_page("STUD")

    @app.get("/c/{slug}", response_class=HTMLResponse)
    def tree_page(slug: str) -> str:
        return render_page(get_or_404(slug)["course_name"])

    @app.get("/c/{slug}/{concept_id}", response_class=HTMLResponse)
    def concept_page(slug: str, concept_id: str) -> str:
        found = get_or_404(slug)
        for c in (found.get("concept_tree") or {}).get("verified_concept_tree", []):
            if c["id"] == concept_id:
                return render_page(f"{c['name']} · {found['course_name']}")
        if concept_id == "pengantar":
            return render_page(f"Pengantar · {found['course_name']}")
        raise HTTPException(404, "Konsep tidak ditemukan.")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def app() -> FastAPI:
    """Factory untuk hosting: uvicorn --factory stud_flow.web:app"""
    return create_app(local=False)


def main() -> None:
    import uvicorn
    from dotenv import load_dotenv

    load_dotenv()
    host = os.environ.get("STUD_WEB_HOST", "127.0.0.1")
    port = int(os.environ.get("STUD_WEB_PORT", "8000"))
    uvicorn.run(create_app(local=host in ("127.0.0.1", "localhost", "::1")), host=host, port=port)

