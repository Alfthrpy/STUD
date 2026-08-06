"""
STUD — Demo wrapper untuk sidang skripsi.

Streamlit UI tipis di atas pipeline CrewAI Flow. Menjalankan pipeline SUNGGUHAN
sebagai subprocess, menstream log ke UI secara real-time sekaligus menyimpannya
ke file, bisa dihentikan di tengah, dan menampilkan hasil (metrik + viewer
interaktif) dari run yang sudah ada.

Jalankan:  uv run streamlit run app.py

Logika murni (yang di-unit-test) ada di stud_flow.demo_support; file ini hanya
merangkai UI + proses + threading.
"""
from __future__ import annotations

import html as html_lib
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from stud_flow.demo_support import (
    DEFAULT_COURSE_DESCRIPTION,
    DEFAULT_COURSE_NAME,
    PDF_SUFFIX,
    RESULT_SUFFIX,
    build_run_env,
    clean_log_lines,
    current_activity,
    discover_results,
    feed_sections,
    interactive_html_for,
    load_run_metrics,
    next_run_dir,
    pdf_export_for,
)

PROJECT_ROOT = Path(__file__).parent
OUTPUT_DIR = PROJECT_ROOT / "output"
RUNS_DIR = PROJECT_ROOT / "runs"


# ── Subprocess runner (thread-based, stop-able) ────────────────────────

class PipelineRun:
    """Owns one live pipeline subprocess and the thread reading its output."""

    def __init__(self, course_name: str, max_concepts: int | None):
        self.course_name = course_name
        self.log_lines: list[str] = []
        self.stopped = False
        self.started_at = datetime.now()
        self._done = False
        self._returncode: int | None = None

        # Each run gets its own self-contained folder: runs/run-N/
        self.run_dir = next_run_dir(RUNS_DIR)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.run_dir / "pipeline.log"

        env = build_run_env(
            os.environ,
            course_name=course_name,
            course_description=st.session_state.get("course_description", ""),
            max_concepts=max_concepts,
            run_output_dir=str(self.run_dir),
        )

        self.proc = subprocess.Popen(
            [sys.executable, "-m", "stud_flow.main"],
            cwd=str(PROJECT_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self) -> None:
        with self.log_path.open("w", encoding="utf-8") as f:
            for line in self.proc.stdout:  # type: ignore[union-attr]
                self.log_lines.append(line.rstrip("\n"))
                f.write(line)
                f.flush()
        self.proc.wait()
        self._returncode = self.proc.returncode
        self._done = True

    def stop(self) -> None:
        self.stopped = True
        if self.proc.poll() is None:
            self.proc.terminate()

    @property
    def status(self) -> str:
        if not self._done:
            return "running"
        if self.stopped:
            return "stopped"
        return "done" if self._returncode == 0 else "error"


_STATUS = {
    "idle": ("Idle", "#64748b"),
    "running": ("Berjalan", "#818cf8"),
    "done": ("Selesai", "#34d399"),
    "stopped": ("Dihentikan", "#fbbf24"),
    "error": ("Gagal", "#f87171"),
}


_FONT = "'Segoe UI', system-ui, -apple-system, sans-serif"


# ── Styling ────────────────────────────────────────────────────────────

def inject_css() -> None:
    st.markdown(
        f"""
        <style>
        html, body, [class*="css"], .app-title, h1, h2, h3 {{ font-family: {_FONT}; }}

        .app-header {{
            border-bottom: 1px solid #1e2a42;
            padding: 0.2rem 0 1.1rem 0;
            margin-bottom: 1.3rem;
        }}
        .app-title {{ font-size: 2.0rem; font-weight: 700; color: #e2e8f0; margin: 0; letter-spacing: -0.01em; }}
        .app-sub   {{ color: #64748b; font-size: 0.97rem; margin-top: 0.25rem; }}

        .card-title {{
            font-weight: 600; font-size: 1.12rem; color: #cbd5e1;
            margin: 0 0 0.75rem 0; display: flex; align-items: center; gap: 0.6rem;
        }}

        .pill {{
            display: inline-block; padding: 0.16rem 0.7rem; border-radius: 999px;
            font-size: 0.78rem; font-weight: 600; color: #0b0f19;
        }}

        .activity {{
            display: flex; align-items: center; gap: 0.7rem;
            background: #141b2e; border: 1px solid #1e2a42; border-left: 3px solid #818cf8;
            border-radius: 10px; padding: 0.75rem 1rem; margin-bottom: 0.9rem;
            color: #e2e8f0; font-size: 1.0rem; font-weight: 500;
        }}
        .activity.done {{ border-left-color: #34d399; }}
        .activity.stopped {{ border-left-color: #fbbf24; }}
        .activity.error {{ border-left-color: #f87171; }}
        .dot {{
            width: 9px; height: 9px; border-radius: 50%; background: #818cf8;
            box-shadow: 0 0 0 0 rgba(129,140,248,0.6); animation: pulse 1.4s infinite;
        }}
        @keyframes pulse {{
            0%   {{ box-shadow: 0 0 0 0 rgba(129,140,248,0.6); }}
            70%  {{ box-shadow: 0 0 0 8px rgba(129,140,248,0); }}
            100% {{ box-shadow: 0 0 0 0 rgba(129,140,248,0); }}
        }}

        .logbox {{
            background: #0b0f19; color: #cbd5e1;
            font-family: 'Consolas', 'JetBrains Mono', 'Courier New', monospace;
            font-size: 0.82rem; line-height: 1.5;
            border-radius: 10px; padding: 0.9rem 1.1rem;
            white-space: pre; overflow: auto;
            max-height: 460px; border: 1px solid #1e2a42;
        }}
        .logbox .muted {{ color: #64748b; font-family: {_FONT}; }}

        /* ── Classified event feed ── */
        .feed {{ display: flex; flex-direction: column; gap: 3px; }}
        .ev {{
            display: flex; align-items: center; gap: 8px;
            padding: 3px 8px; border-radius: 7px;
            background: #0d1424; border: 1px solid #1e2a42; border-left: 3px solid #475569;
        }}
        .ev.ev-in {{ margin-left: 22px; background: transparent; border-color: #172238; }}
        .ev .badge {{
            font-size: 0.62rem; font-weight: 700; letter-spacing: 0.05em;
            padding: 1px 6px; border-radius: 4px; color: #0b0f19;
            min-width: 56px; text-align: center; flex-shrink: 0;
        }}
        .ev .txt {{ color: #d3dce8; font-size: 0.84rem; font-family: {_FONT}; }}
        .ev .cnt {{ color: #64748b; font-size: 0.76rem; }}
        .ev.active {{ box-shadow: 0 0 0 1px #818cf8; }}

        /* clickable rows (events with output detail) */
        details.ev-exp {{ display: block; padding: 0; }}
        details.ev-exp > summary {{
            display: flex; align-items: center; gap: 8px; padding: 3px 8px;
            cursor: pointer; list-style: none;
        }}
        details.ev-exp > summary::-webkit-details-marker {{ display: none; }}
        details.ev-exp .chev {{ margin-left: auto; color: #64748b; font-size: 0.7rem; }}
        details.ev-exp[open] .chev {{ transform: rotate(90deg); }}
        .detail {{
            padding: 8px 11px; background: #070a12; border-top: 1px solid #1e2a42;
            max-height: 340px; overflow: auto;
        }}
        .detail .para {{
            color: #9fb0c4; font-family: {_FONT}; font-size: 0.8rem; line-height: 1.5;
            margin: 0 0 7px 0; word-break: break-word; white-space: normal;
        }}
        .detail .para:last-child {{ margin-bottom: 0; }}

        /* ── customize event colours here (border + badge per type) ── */
        .ev-task    {{ border-left-color: #3b82f6; }} .ev-task    .badge {{ background: #3b82f6; }}
        .ev-agent   {{ border-left-color: #a855f7; }} .ev-agent   .badge {{ background: #a855f7; color:#fff; }}
        .ev-tool    {{ border-left-color: #10b981; }} .ev-tool    .badge {{ background: #10b981; }}
        .ev-output  {{ border-left-color: #14b8a6; }} .ev-output  .badge {{ background: #14b8a6; }}
        .ev-ok      {{ border-left-color: #34d399; }} .ev-ok      .badge {{ background: #34d399; }}
        .ev-retry   {{ border-left-color: #fbbf24; }} .ev-retry   .badge {{ background: #fbbf24; }}
        .ev-concept {{ border-left-color: #818cf8; }} .ev-concept .badge {{ background: #818cf8; }}
        .ev-info    {{ border-left-color: #475569; }} .ev-info    .badge {{ background: #64748b; color:#e2e8f0; }}

        .metric-row {{ display: flex; gap: 0.9rem; flex-wrap: wrap; }}
        .metric {{
            flex: 1; min-width: 120px; background: #1a2035;
            border: 1px solid #1e2a42; border-radius: 12px; padding: 0.85rem 1rem;
        }}
        .metric .val {{ font-size: 1.6rem; font-weight: 700; color: #a5b4fc; }}
        .metric .lbl {{ color: #64748b; font-size: 0.82rem; margin-top: 0.15rem; }}

        section[data-testid="stSidebar"] {{ border-right: 1px solid #1e2a42; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def pill(status: str) -> str:
    label, color = _STATUS.get(status, _STATUS["idle"])
    return f'<span class="pill" style="background:{color}">{label}</span>'


_KIND_LABEL = {
    "task": "TASK", "agent": "AGENT", "tool": "TOOL", "output": "HASIL",
    "ok": "OK", "retry": "RETRY", "concept": "KONSEP", "info": "INFO",
}


def _row_html(row, active: bool = False) -> str:
    label = _KIND_LABEL.get(row.kind, "INFO")
    cls = f"ev ev-{row.kind}" + (" ev-in" if row.indent else "") + (" active" if active else "")
    cnt = f'<span class="cnt">×{row.count}</span>' if row.count > 1 else ""
    dot = '<span class="dot"></span>' if active else ""
    inner = (
        f'<span class="badge">{label}</span>'
        f'<span class="txt">{html_lib.escape(row.text)}</span>{cnt}{dot}'
    )
    if row.detail:
        paras = "".join(f'<div class="para">{html_lib.escape(p)}</div>' for p in row.detail)
        return (
            f'<details class="{cls} ev-exp"><summary>{inner}'
            f'<span class="chev">▸</span></summary>'
            f'<div class="detail">{paras}</div></details>'
        )
    return f'<div class="{cls}">{inner}</div>'


# ── Sidebar (inputs + controls) ────────────────────────────────────────

def sidebar() -> None:
    with st.sidebar:
        st.markdown("### Konfigurasi")
        st.text_input(
            "Nama mata kuliah",
            key="course_name",
            value=st.session_state.get("course_name", DEFAULT_COURSE_NAME),
        )
        st.text_area(
            "Deskripsi mata kuliah",
            key="course_description",
            value=st.session_state.get("course_description", DEFAULT_COURSE_DESCRIPTION),
            height=170,
        )

        st.divider()
        limit = st.checkbox(
            "Batasi jumlah konsep",
            value=st.session_state.get("limit_concepts", False),
            key="limit_concepts",
        )
        max_concepts = None
        if limit:
            max_concepts = st.number_input(
                "Maks. konsep", min_value=1, max_value=50, value=1, step=1, key="max_concepts_val"
            )

        st.divider()
        run = st.session_state.get("run")
        is_running = run is not None and run.status == "running"

        c1, c2 = st.columns(2)
        with c1:
            if st.button("▶ Jalankan", type="primary", use_container_width=True, disabled=is_running):
                st.session_state.run = PipelineRun(
                    course_name=st.session_state.course_name,
                    max_concepts=int(max_concepts) if max_concepts else None,
                )
                st.rerun()
        with c2:
            if st.button("■ Hentikan", use_container_width=True, disabled=not is_running):
                run.stop()
                st.rerun()


# ── Main panels ────────────────────────────────────────────────────────

def _render_process() -> None:
    run: PipelineRun | None = st.session_state.get("run")
    status = run.status if run else "idle"

    st.markdown(
        f'<div class="card-title">Proses pipeline &nbsp; {pill(status)}</div>',
        unsafe_allow_html=True,
    )

    if run is None:
        st.markdown(
            '<div class="logbox"><span class="muted">Belum ada run. '
            'Isi konfigurasi di kiri lalu tekan “Jalankan”.</span></div>',
            unsafe_allow_html=True,
        )
        return

    clean = clean_log_lines(run.log_lines)

    activity = current_activity(clean)
    variant = {"running": "", "done": " done", "stopped": " stopped", "error": " error"}.get(status, "")
    dot = '<span class="dot"></span>' if status == "running" else ""
    st.markdown(
        f'<div class="activity{variant}">{dot}<span>{html_lib.escape(activity)}</span></div>',
        unsafe_allow_html=True,
    )

    sections = feed_sections(run.log_lines)
    if not sections:
        st.markdown('<div class="logbox"><span class="muted">Memulai proses…</span></div>',
                    unsafe_allow_html=True)
    else:
        for i, (title, rows) in enumerate(sections):
            is_last_phase = i == len(sections) - 1
            with st.expander(title, expanded=is_last_phase):
                last = len(rows) - 1
                html = "".join(
                    _row_html(r, active=(status == "running" and is_last_phase and j == last))
                    for j, r in enumerate(rows)
                )
                st.markdown(f'<div class="feed">{html}</div>', unsafe_allow_html=True)

    if status == "running":
        elapsed = (datetime.now() - run.started_at).seconds
        st.caption(f"{elapsed//60}m {elapsed%60}s · {run.log_path}")
    else:
        st.caption(str(run.log_path))


@st.fragment(run_every=0.8)
def _live_process() -> None:
    """Auto-refresh only the process panel (not the whole page) while running,
    so the page scroll position isn't reset every tick."""
    _render_process()
    run: PipelineRun | None = st.session_state.get("run")
    if run is None or run.status != "running":
        st.rerun()  


def process_panel() -> None:
    run: PipelineRun | None = st.session_state.get("run")
    if run is not None and run.status == "running":
        _live_process()
    else:
        _render_process()


def results_panel() -> None:
    st.markdown('<div class="card-title">Hasil</div>', unsafe_allow_html=True)

    runs = sorted(
        discover_results(RUNS_DIR) + discover_results(OUTPUT_DIR),
        key=lambda r: r.mtime,
        reverse=True,
    )
    if not runs:
        st.info("Belum ada hasil. Jalankan pipeline hingga selesai terlebih dahulu.")
        return

    labels = [r.label for r in runs]
    idx = st.selectbox(
        "Pilih hasil", range(len(runs)), format_func=lambda i: labels[i], key="result_idx"
    )
    chosen = runs[idx]

    m = load_run_metrics(chosen.result_path)
    metrics = [
        (m["concepts"], "Konsep"),
        (m["slides"], "Slide"),
        (m["glossary_terms"], "Istilah"),
        (f'{m["total_tokens"]:,}', "Token"),
        (f'{m["latency_total_seconds"]:.0f}s', "Durasi"),
    ]
    cards = "".join(
        f'<div class="metric"><div class="val">{v}</div><div class="lbl">{l}</div></div>'
        for v, l in metrics
    )
    st.markdown(f'<div class="metric-row">{cards}</div>', unsafe_allow_html=True)
    st.write("")

    html_path = chosen.html_path or interactive_html_for(chosen.result_path)
    if html_path and Path(html_path).exists():
        html = Path(html_path).read_text(encoding="utf-8")
        components.html(html, height=820, scrolling=True)
    else:
        st.warning("Viewer interaktif (`*_interactive.html`) tidak ditemukan untuk hasil ini.")

    st.write("")
    _pdf_export_control(chosen.result_path)


def _generate_and_offer_pdf(result_path: Path, pdf_path: Path, key_suffix: str) -> None:
    with st.spinner("Membuat PDF…"):
        try:
            from stud_flow.pdf_exporter import generate_pdf
            generate_pdf(str(result_path), str(pdf_path))
        except RuntimeError as exc:
            st.error(str(exc))
            return
    st.success("PDF berhasil dibuat.")
    st.download_button(
        "Unduh PDF",
        data=pdf_path.read_bytes(),
        file_name=pdf_path.name,
        mime="application/pdf",
        key=f"pdf-dl-{pdf_path.name}-{key_suffix}",
    )


def _pdf_export_control(result_path: Path) -> None:
    pdf_path = result_path.with_name(result_path.name[: -len(RESULT_SUFFIX)] + PDF_SUFFIX)
    existing_pdf = pdf_export_for(result_path)
    is_stale = bool(existing_pdf) and existing_pdf.stat().st_mtime < result_path.stat().st_mtime

    if existing_pdf and not is_stale:
        st.download_button(
            "Unduh PDF",
            data=existing_pdf.read_bytes(),
            file_name=existing_pdf.name,
            mime="application/pdf",
            key=f"pdf-dl-{existing_pdf.name}-cached",
        )
        if st.button("Buat ulang PDF", key=f"pdf-regen-{pdf_path.name}"):
            _generate_and_offer_pdf(result_path, pdf_path, key_suffix="regen")
    else:
        if is_stale:
            st.caption("PDF tersimpan sudah usang (hasil diperbarui) — buat ulang untuk memuat perubahan terbaru.")
        if st.button("Ekspor PDF", key=f"pdf-export-{pdf_path.name}"):
            _generate_and_offer_pdf(result_path, pdf_path, key_suffix="fresh")


# ── Entry ──────────────────────────────────────────────────────────────

def main() -> None:
    st.set_page_config(page_title="STUD · Demo Pipeline", page_icon="📖", layout="wide")
    inject_css()

    st.markdown(
        '<div class="app-header">'
        '<div class="app-title">STUD — Generator Media Pembelajaran</div>'
        '<div class="app-sub">Demonstrasi pipeline agentic: dekomposisi konsep · '
        'retrieval berbasis referensi · penyusunan & audit slide</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    sidebar()

    # Radio-based view switch (persisted in session_state) instead of st.tabs:
    # tabs reset to the first one on every auto-rerun, which made the log vanish.
    view = st.radio(
        "Tampilan", ["Proses", "Hasil"], horizontal=True,
        label_visibility="collapsed", key="view",
    )
    if view == "Proses":
        process_panel()
    else:
        results_panel()


if __name__ == "__main__":
    main()
