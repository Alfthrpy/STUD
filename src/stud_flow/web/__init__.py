"""Web service STUD.

  /                          landing page, katalog, formulir pembuatan
  /cara-kerja                cara kerja sistem dan penelitian di baliknya
  /c/{slug}                  peta satu mata kuliah
  /c/{slug}/{concept_id}     materi satu konsep
  /api/courses[/{slug}]      data JSON
  /api/courses/{slug}/export unduhan satu berkas HTML

Membuat materi memakai saldo LLM pemilik server. Yang boleh memintanya:
  - server lokal (`stud-web` di alamat loopback): siapa saja
  - pemegang STUD_ADMIN_TOKEN
  - pengunjung publik, bila STUD_PUBLIC_QUOTA diisi (lihat guard.py dan screening.py)
API key hanya ada di environment server; tidak pernah dikirim ke browser atau ditulis ke hasil.
"""
from __future__ import annotations

import html
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from stud_flow import store
from stud_flow.view import build_view, catalog_row
from stud_flow.web import backup
from stud_flow.web.guard import COOKIE, Guard, QuotaExceeded

STATIC = Path(__file__).parent / "static"
MAX_QUEUE = 5
MAX_BODY = 10_000
RUN_TIMEOUT = 45 * 60
PUBLIC_MAX_CONCEPTS = 6
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self'; form-action 'self'; "
    "base-uri 'none'; frame-ancestors 'self' https://huggingface.co"
)

SECRETS = ("OPENROUTER_API_KEY", "HF_TOKEN", "STUD_ADMIN_TOKEN", "STUD_SECRET")


class CourseRequest(BaseModel):
    course_name: str = Field(min_length=3, max_length=120)
    course_description: str = Field(default="", max_length=600)
    course_language: str = Field(default="", pattern="^(|Bahasa Indonesia|English)$")
    max_concepts: int = Field(default=0, ge=0, le=40)


class Worker:
    """Antrean satu per satu; tiap run adalah proses terpisah sehingga crash tidak menjatuhkan server."""

    def __init__(self, guard: Guard) -> None:
        self.queue: queue.Queue[str] = queue.Queue()
        self.guard = guard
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
            slug = self.queue.get()
            try:
                self.run(slug)
            except Exception as e:  # noqa: BLE001 - satu run rusak tidak boleh mematikan antrean
                print(f"worker: {slug}: {e}", file=sys.stderr)

    def run(self, slug: str) -> None:
        log = store.courses_dir().parent / "logs" / f"{slug}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        # Pipeline tidak butuh rahasia web; jangan diwariskan
        env = {k: v for k, v in os.environ.items() if k not in ("STUD_ADMIN_TOKEN", "STUD_SECRET", "HF_TOKEN")}
        with log.open("w", encoding="utf-8") as f:
            for _ in range(2):  # percobaan kedua hanya mengerjakan konsep yang belum jadi
                try:
                    code: object = subprocess.call(
                        [sys.executable, "-m", "stud_flow.main", "--slug", slug], stdin=subprocess.DEVNULL, stdout=f,
                        stderr=subprocess.STDOUT, timeout=RUN_TIMEOUT, env={**env, "PYTHONUNBUFFERED": "1"},
                    )
                except subprocess.TimeoutExpired:
                    code = "waktu habis"
                course = store.load(slug)
                if not course or course["status"] in ("done", "rejected"):
                    return
        course.update(status="failed", message=course.get("message") or f"Proses berhenti (kode {code}).")
        store.save(course)
        print(f"worker: {slug} gagal ({code})\n{log_tail(log)}", file=sys.stderr, flush=True)
        if course.get("owner"):
            self.guard.refund(course["owner"])


def log_tail(log: Path, lines: int = 12) -> str:
    """Akhir log run untuk pemilik server, kunci API disamarkan."""
    text = "\n".join([x for x in log.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()][-lines:])
    for name in SECRETS:
        if value := os.environ.get(name, "").strip():
            text = text.replace(value, "***")
    return re.sub(r"(sk-|hf_)[\w-]{6,}", r"\1***", text)[-3000:]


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


def client_ip(request: Request) -> str:
    """Di belakang proxy, STUD_IP_HEADER menunjuk header yang diisi proxy; nilai paling kanan yang dipercaya."""
    header = os.environ.get("STUD_IP_HEADER", "")
    value = request.headers.get(header, "") if header else ""
    return value.split(",")[-1].strip() or (request.client.host if request.client else "?")


def create_app(local: bool = False) -> FastAPI:
    app = FastAPI(title="STUD", docs_url="/api/docs" if local else None, redoc_url=None,
                  openapi_url="/api/openapi.json" if local else None)
    if local:  # cegah DNS rebinding ke server lokal yang boleh membuat materi tanpa token
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    guard = app.state.guard = Guard(store.courses_dir().parent)
    worker = app.state.worker = Worker(guard)
    create_lock = threading.Lock()

    # Run yang ditinggal mati oleh server sebelumnya
    for c in store.all_courses():
        if c.get("status") in store.ACTIVE:
            c.update(status="failed", message="Server dimulai ulang saat materi dibuat. Bisa dilanjutkan.")
            store.save(c)
            if c.get("owner"):
                guard.refund(c["owner"])

    @app.middleware("http")
    async def protect(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.method not in ("GET", "HEAD"):
            size = request.headers.get("content-length", "")
            if not size.isdigit() or int(size) > MAX_BODY:
                return JSONResponse({"detail": "Permintaan terlalu besar."}, 413)
        response = await call_next(request)
        if not request.url.path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    def is_admin(x_admin_token: str = Header(default="")) -> bool:
        """Token yang salah ditolak, bukan diam-diam dianggap pengunjung."""
        token = os.environ.get("STUD_ADMIN_TOKEN", "")
        if x_admin_token and not (token and secrets.compare_digest(x_admin_token.encode(), token.encode())):
            raise HTTPException(401, "Token admin salah.")
        return bool(x_admin_token) or (local and not token)

    def admin_only(admin: bool = Depends(is_admin)) -> None:
        if not admin:
            raise HTTPException(401, "Hanya untuk admin.")

    def get_or_404(slug: str) -> dict:
        course = store.load(slug)
        if course is None or course.get("hidden"):
            raise HTTPException(404, "Mata kuliah tidak ditemukan.")
        return course

    def check_capacity() -> None:
        if sum(c.get("status") in store.ACTIVE for c in store.all_courses()) >= MAX_QUEUE:
            raise HTTPException(429, "Antrean penuh. Coba lagi setelah salah satu selesai.")

    @app.get("/healthz")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/config")
    def config(request: Request, response: Response, admin: bool = Depends(is_admin)) -> dict:
        visitor = guard.visitor(request.cookies.get(COOKIE, ""))
        if guard.quota and not admin and not visitor:
            response.set_cookie(COOKIE, guard.new_cookie(), max_age=400 * 86400, httponly=True, samesite="lax",
                                secure=not local)
        response.headers["Cache-Control"] = "no-store"
        return {"admin": admin, "quota": guard.quota, "left": guard.left(visitor),
                "contact": os.environ.get("STUD_CONTACT_EMAIL", "")}

    @app.get("/api/courses")
    def courses(admin: bool = Depends(is_admin)) -> list[dict]:
        shown = [c for c in store.all_courses() if not c.get("hidden") and c.get("status") != "rejected"]
        # Topik pengunjung baru terlihat setelah lolos saringan, yaitu begitu pohonnya jadi
        return [catalog_row(c) for c in shown
                if admin or (c.get("status") != "failed" and (c.get("concept_tree") or not c.get("public")))]

    @app.get("/api/courses/{slug}")
    def course(slug: str) -> dict:
        found = get_or_404(slug)
        if found["status"] == "rejected":
            found["course_name"] = "Topik ini tidak bisa dibuat"
        return build_view(found)

    @app.get("/api/courses/{slug}/export")
    def export(slug: str) -> HTMLResponse:
        view = build_view(get_or_404(slug))
        return HTMLResponse(render_page(view["name"], view),
                            headers={"Content-Disposition": f'attachment; filename="{slug}.html"'})

    @app.post("/api/courses", status_code=202)
    def create(req: CourseRequest, request: Request, admin: bool = Depends(is_admin)) -> dict:
        course = req.model_dump()
        with create_lock:  # kapasitas dan jatah diperiksa bersama pendaftarannya
            check_capacity()
            if not admin:
                if not guard.quota:
                    raise HTTPException(403, "Pembuatan peta di server ini hanya untuk admin.")
                visitor = guard.visitor(request.cookies.get(COOKIE, ""))
                try:
                    guard.take(visitor, client_ip(request))
                except QuotaExceeded as e:
                    raise HTTPException(429, str(e)) from e
                course["max_concepts"] = min(course["max_concepts"] or PUBLIC_MAX_CONCEPTS, PUBLIC_MAX_CONCEPTS)
                course.update(public=True, owner=visitor)
            created = store.create(course)
        worker.submit(created["slug"])
        return {"slug": created["slug"]}

    @app.post("/api/courses/{slug}/resume", status_code=202, dependencies=[Depends(admin_only)])
    def resume(slug: str) -> dict:
        found = get_or_404(slug)
        if found["status"] != "failed":
            raise HTTPException(409, "Hanya materi yang terhenti yang bisa dilanjutkan.")
        check_capacity()
        found.update(status="queued", message="")
        store.save(found)
        worker.submit(slug)
        return {"slug": slug}

    @app.post("/api/courses/{slug}/hide", dependencies=[Depends(admin_only)])
    def hide(slug: str) -> dict:
        """Tarik dari katalog; berkasnya tetap ada di server."""
        found = get_or_404(slug)
        if found["status"] in store.ACTIVE:
            raise HTTPException(409, "Tunggu sampai selesai ditulis.")
        found["hidden"] = True
        store.save(found)
        return {"slug": slug}

    @app.get("/cara-kerja", response_class=HTMLResponse)
    def about() -> str:
        return render_page("Cara kerja STUD")

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return render_page("STUD, topik apa pun jadi peta yang bisa kamu mainkan")

    @app.get("/c/{slug}", response_class=HTMLResponse)
    def tree_page(slug: str) -> str:
        return render_page(get_or_404(slug)["course_name"])

    @app.get("/c/{slug}/{concept_id}", response_class=HTMLResponse)
    def concept_page(slug: str, concept_id: str) -> str:
        found = get_or_404(slug)
        for c in (found.get("concept_tree") or {}).get("verified_concept_tree", []):
            if c["id"] == concept_id:
                return render_page(f"{c['name']} · {found['course_name']}")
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
    for name in SECRETS:  # spasi atau baris baru yang ikut tertempel membuat kunci ditolak
        if name in os.environ:
            os.environ[name] = os.environ[name].strip()
    host = os.environ.get("STUD_WEB_HOST", "127.0.0.1")
    port = int(os.environ.get("STUD_WEB_PORT", "8000"))
    missing = [k for k, needed in (("OPENROUTER_API_KEY", True), ("HF_TOKEN", bool(os.environ.get("STUD_BACKUP_DATASET"))))
               if needed and not os.environ.get(k)]
    if host not in ("127.0.0.1", "localhost", "::1") and missing:
        print(f"Pembuatan peta untuk publik ditutup, belum diisi: {', '.join(missing)}")
        os.environ["STUD_PUBLIC_QUOTA"] = "0"
    backup.start(store.courses_dir().parent)
    uvicorn.run(create_app(local=host in ("127.0.0.1", "localhost", "::1")), host=host, port=port, server_header=False)

